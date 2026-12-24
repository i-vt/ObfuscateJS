"""Zero-dependency HTTP server for the ObfuscateJS web UI and REST API.

Static UI (runs the pipeline client-side):
    GET  /                    -> webui/index.html (+ static assets)

API:
    GET  /api/health          -> {"status": "ok"}
    GET  /api/config          -> {"host", "port", "stages", "corpus_total"}
    GET  /api/corpus?n=8      -> {"snippets": [...], "total": <corpus size>}
    POST /api/obfuscate       -> server-side pipeline run (see obfuscate_api)

Configuration (default port 32552):
    config.ini [server] section, overridden by OBFUSCATE_HOST / OBFUSCATE_PORT.

    python3 server.py                 # http://0.0.0.0:32552
    OBFUSCATE_PORT=9000 python3 server.py
"""
import configparser
import gzip
import hmac
import json
import os
import random
import secrets
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import applog
import obfuscate

BASE_DIR = Path(__file__).resolve().parent
WEBUI_DIR = Path(os.environ.get("OBFUSCATE_WEBUI_DIR", BASE_DIR / "webui"))
DEADCODE_DIR = Path(os.environ.get("OBFUSCATE_DEADCODE_DIR", BASE_DIR / "deadcode"))
CONFIG_PATH = Path(os.environ.get("OBFUSCATE_CONFIG", BASE_DIR / "config.ini"))

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 32552

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json",
    ".webmanifest": "application/manifest+json",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}

# Request guards for the API.
MAX_BODY_BYTES = 2 * 1024 * 1024       # 2 MB request ceiling
MAX_CODE_BYTES = 512 * 1024            # 512 KB payload ceiling
MAX_DECLARATIONS = 20000
MAX_CAVES = 5000
MAX_BATCH_ITEMS = 25

# Authentication: set OBF_API_KEY to require X-API-Key on write endpoints.
API_KEY = os.environ.get("OBF_API_KEY", "")

# Rate limiting: OBF_RATE_LIMIT requests per minute per client (0 disables).
RATE_LIMIT = float(os.environ.get("OBF_RATE_LIMIT", "30"))
RATE_BURST = float(os.environ.get("OBF_RATE_BURST", "60"))

APP_VERSION = "2.1.0"
START_TIME = time.monotonic()

# Named parameter bundles for API consumers. "light" also restricts the
# stage list to the classic encoding stages; explicit request fields always
# override the preset.
API_PRESETS = {
    "light": {
        "stages": ["base64", "chunks", "varsplit", "strings"],
        "declarations": 50,
        "caves": 10,
        "stringRatio": 0.8,
        "commentProbability": 0.15,
    },
    "medium": {
        "stages": None,  # all stages
        "declarations": 500,
        "caves": 100,
        "stringRatio": 0.8,
        "commentProbability": 0.15,
    },
    "heavy": {
        "stages": None,
        "declarations": 1500,
        "caves": 420,
        "stringRatio": 0.9,
        "commentProbability": 0.25,
    },
}
DEFAULT_PRESET = "medium"


def load_config(config_path=None, env=None):
    """Resolve host/port: built-in defaults < config.ini < environment."""
    config_path = Path(config_path) if config_path else CONFIG_PATH
    env = os.environ if env is None else env
    host, port = DEFAULT_HOST, DEFAULT_PORT

    parser = configparser.ConfigParser()
    if config_path.is_file() and parser.read(config_path):
        host = parser.get("server", "host", fallback=host)
        port = parser.getint("server", "port", fallback=port)

    if env.get("OBFUSCATE_HOST"):
        host = env["OBFUSCATE_HOST"]
    if env.get("OBFUSCATE_PORT"):
        port = int(env["OBFUSCATE_PORT"])

    # fail fast on a broken configuration, naming the offending value
    if not isinstance(host, str) or not host.strip():
        raise ValueError("server host must be a non-empty string")
    if not isinstance(port, int) or isinstance(port, bool) or not (1 <= port <= 65535):
        raise ValueError(f"server port must be an integer between 1 and 65535 (got {port!r})")
    return {"host": host.strip(), "port": port}


class _Bucket:
    __slots__ = ("tokens", "updated", "seen")


_buckets = {}
_buckets_lock = threading.Lock()
_BUCKET_SWEEP_INTERVAL = 300.0   # seconds between sweeps
_bucket_last_sweep = 0.0


def _rate_allow(client):
    """Token-bucket check; returns seconds to retry after, or 0 when allowed."""
    if RATE_LIMIT <= 0:
        return 0.0
    refill = RATE_LIMIT / 60.0
    global _bucket_last_sweep
    with _buckets_lock:
        now = time.monotonic()
        # sweep stale clients so the bucket table cannot grow without bound
        if now - _bucket_last_sweep > _BUCKET_SWEEP_INTERVAL:
            stale = [c for c, b in _buckets.items()
                     if now - b.seen > _BUCKET_SWEEP_INTERVAL]
            for c in stale:
                del _buckets[c]
            _bucket_last_sweep = now
        bucket = _buckets.get(client)
        if bucket is None:
            bucket = _Bucket()
            bucket.tokens = RATE_BURST
            bucket.updated = now
            _buckets[client] = bucket
        bucket.seen = now
        bucket.tokens = min(RATE_BURST,
                            bucket.tokens + (now - bucket.updated) * refill)
        bucket.updated = now
        if bucket.tokens >= 1.0:
            bucket.tokens -= 1.0
            return 0.0
        return (1.0 - bucket.tokens) / refill


JOBS = {}
JOBS_LOCK = threading.Lock()
JOB_TTL_SECONDS = 3600


def _jobs_cleanup():
    now = time.time()
    with JOBS_LOCK:
        stale = [jid for jid, job in JOBS.items()
                 if now - job["created"] > JOB_TTL_SECONDS]
        for jid in stale:
            del JOBS[jid]


def job_submit(payload):
    """Run the pipeline in the background; returns the job id."""
    _jobs_cleanup()
    job_id = secrets.token_hex(8)
    with JOBS_LOCK:
        JOBS[job_id] = {"status": "pending", "created": time.time(),
                        "result": None, "error": None}

    def work():
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "running"
        try:
            result, error = obfuscate_api(payload)
        except Exception:
            applog.error("jobs", f"job {job_id} crashed",
                         traceback=traceback.format_exc()[-800:])
            result, error = None, "internal pipeline error"
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "done" if error is None else "failed"
            JOBS[job_id]["result"] = result
            JOBS[job_id]["error"] = error

    threading.Thread(target=work, daemon=True).start()
    applog.info("jobs", f"job {job_id} submitted")
    return job_id


def job_status(job_id):
    _jobs_cleanup()
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return None
        out = {"job_id": job_id, "status": job["status"],
               "created": job["created"]}
        if job["status"] == "done" and job["result"] is not None:
            out["result"] = job["result"]
        if job["error"] is not None:
            out["error"] = job["error"]
        return out


def obfuscate_batch_api(payload):
    """Validate a batch request and run each item through the pipeline."""
    if not isinstance(payload, dict):
        return None, "request body must be a JSON object"
    items = payload.get("items")
    if not isinstance(items, list) or not items:
        return None, "'items' must be a non-empty list"
    if len(items) > MAX_BATCH_ITEMS:
        return None, f"too many items (max {MAX_BATCH_ITEMS})"
    results = []
    for index, item in enumerate(items):
        entry = {"index": index}
        if not isinstance(item, dict):
            entry["error"] = "item must be an object"
            results.append(entry)
            continue
        merged = dict(item)
        entry["name"] = str(merged.pop("name", f"item{index}"))
        result, error = obfuscate_api(merged)
        if error:
            entry["error"] = error
        else:
            entry.update(result)
        results.append(entry)
    return {"results": results}, None


_SELFTEST = {"ok": None, "checked": 0.0}


def _selftest():
    """Run one tiny pipeline pass; cached for 60 seconds."""
    if time.time() - _SELFTEST["checked"] < 60 and _SELFTEST["ok"] is not None:
        return _SELFTEST["ok"]
    try:
        obfuscate.run_pipeline("console.log('selftest');", stages=["base64"],
                               seed=1)
        _SELFTEST["ok"] = True
    except Exception:
        _SELFTEST["ok"] = False
    _SELFTEST["checked"] = time.time()
    return _SELFTEST["ok"]


def corpus_files(deadcode_dir=DEADCODE_DIR):
    if not deadcode_dir.is_dir():
        return []
    return sorted(deadcode_dir.rglob("*.js"))


def corpus_samples(n=8, deadcode_dir=DEADCODE_DIR, rng=None):
    """Up to `n` random dead-code snippets plus the total corpus size."""
    rng = rng or random
    files = corpus_files(deadcode_dir)
    snippets = []
    for path in rng.sample(files, min(max(0, n), len(files))):
        try:
            snippets.append(path.read_text(encoding="utf-8", errors="ignore"))
        except OSError:
            continue
    return {"snippets": snippets, "total": len(files)}


def obfuscate_api(payload):
    """Validate an /api/obfuscate request body and run the pipeline.

    Returns (result_dict, None) on success or (None, error_message) on failure.
    """
    if not isinstance(payload, dict):
        return None, "request body must be a JSON object"

    code = payload.get("code")
    if not isinstance(code, str) or not code.strip():
        return None, "'code' must be a non-empty string"
    if len(code.encode("utf-8")) > MAX_CODE_BYTES:
        return None, f"'code' exceeds {MAX_CODE_BYTES // 1024} KB limit"

    stages = payload.get("stages")
    if stages is not None:
        if not isinstance(stages, list) or not all(isinstance(s, str) for s in stages):
            return None, "'stages' must be a list of stage names"
        unknown = [s for s in stages if s not in obfuscate.STAGES]
        if unknown:
            return None, f"unknown stage(s): {', '.join(unknown)}"

    preset_name = payload.get("preset", DEFAULT_PRESET)
    if not isinstance(preset_name, str) or preset_name not in API_PRESETS:
        return None, f"'preset' must be one of: {', '.join(API_PRESETS)}"
    preset = API_PRESETS[preset_name]

    def _int(name, default, lo, hi):
        value = payload.get(name, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"'{name}' must be a number")
        return max(lo, min(hi, int(value)))

    def _float(name, default):
        value = payload.get(name, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"'{name}' must be a number")
        return max(0.0, min(1.0, float(value)))

    try:
        declarations = _int("declarations", preset["declarations"], 0, MAX_DECLARATIONS)
        caves = _int("caves", preset["caves"], 0, MAX_CAVES)
        string_ratio = _float("stringRatio", preset["stringRatio"])
        comment_probability = _float("commentProbability", preset["commentProbability"])
    except ValueError as exc:
        return None, str(exc)

    seed = payload.get("seed")
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
        return None, "'seed' must be an integer or null"

    try:
        output = obfuscate.run_pipeline(
            code,
            stages=stages or preset["stages"] or obfuscate.STAGES,
            seed=seed,
            declaration_count=declarations,
            cave_count=caves,
            string_ratio=string_ratio,
            comment_probability=comment_probability,
            deadcode_dir=str(DEADCODE_DIR),
        )
    except ValueError as exc:
        return None, str(exc)
    result = {
        "output": output,
        "stats": {
            "inputBytes": len(code.encode("utf-8")),
            "outputBytes": len(output.encode("utf-8")),
        },
        "seed": seed,
    }
    return result, None


class ObfuscateHandler(BaseHTTPRequestHandler):
    server_version = "ObfuscateJS/2.1"

    # -- helpers ------------------------------------------------------
    def _send_json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        accept = self.headers.get("Accept-Encoding", "").lower()
        if len(body) > 1024 and "gzip" in accept:
            body = gzip.compress(body)
            self._last_status = status
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self._last_status = status
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path):
        try:
            body = path.read_bytes()
        except OSError:
            self._send_json({"error": "not found"}, status=404)
            return
        ctype = CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")
        self._last_status = 200
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self):
        """Parse the request body as JSON; returns (payload, error)."""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self.close_connection = True  # unread bytes would poison keep-alive
            return None, "invalid Content-Length header"
        if length <= 0:
            return None, "empty request body"
        if length > MAX_BODY_BYTES:
            # refuse without reading: the client may still be sending the
            # body, so this connection must not be reused
            self.close_connection = True
            return None, "request body too large"
        try:
            return json.loads(self.rfile.read(length)), None
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None, "request body is not valid JSON"

    # -- CORS: the API is meant to be driven by agents and tools --------
    def end_headers(self):
        if urlparse(self.path).path.startswith("/api/"):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Expose-Headers", "Retry-After")
        super().end_headers()

    def do_OPTIONS(self):
        if urlparse(self.path).path.startswith("/api/"):
            self._last_status = 204
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-API-Key")
            self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self._send_json({"error": "not found"}, status=404)

    # -- routes -------------------------------------------------------
    def do_GET(self):
        started = time.monotonic()
        try:
            self._do_GET()
        except (BrokenPipeError, ConnectionResetError):
            pass  # client went away mid-response
        except Exception:
            self._safe_500()
        finally:
            self._log_request("GET", started)

    def do_POST(self):
        started = time.monotonic()
        try:
            self._do_POST()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            self._safe_500()
        finally:
            self._log_request("POST", started)

    def _log_request(self, method, started):
        try:
            applog.info("http", f"{method} {urlparse(self.path).path}",
                        status=getattr(self, "_last_status", 0),
                        client=self.client_address[0],
                        ms=int((time.monotonic() - started) * 1000))
        except Exception:
            pass

    def _safe_500(self):
        """Last-resort error response: never leave the client hanging."""
        applog.error("server", "unhandled exception",
                     traceback=traceback.format_exc()[-1500:])
        try:
            self._send_json({"error": "internal server error"}, status=500)
        except Exception:
            pass

    def _check_auth(self):
        """API-key check for write endpoints. Disabled when OBF_API_KEY is unset."""
        if not API_KEY:
            return True
        provided = self.headers.get("X-API-Key", "")
        if hmac.compare_digest(provided.encode("utf-8"), API_KEY.encode("utf-8")):
            return True
        applog.warning("auth", "rejected request with missing or invalid key",
                       client=self.client_address[0])
        self._send_json({"error": "invalid or missing API key"}, status=401)
        return False

    def _check_rate_limit(self):
        """Token-bucket rate limit per client. Returns True when allowed."""
        retry = _rate_allow(self.client_address[0])
        if retry <= 0:
            return True
        applog.warning("ratelimit", "request throttled",
                       client=self.client_address[0], retry_after=round(retry))
        self._last_status = 429
        self.send_response(429)
        self.send_header("Content-Type", "application/json")
        self.send_header("Retry-After", str(int(retry) + 1))
        self.end_headers()
        self.wfile.write(json.dumps({
            "error": "rate limit exceeded",
            "retry_after_seconds": int(retry) + 1,
        }).encode("utf-8"))
        return False

    def _do_GET(self):
        parsed = urlparse(self.path)
        route = parsed.path.rstrip("/") or "/"

        if route == "/api/health":
            self._send_json({
                "status": "ok",
                "version": APP_VERSION,
                "uptime_s": int(time.monotonic() - START_TIME),
                "corpus_total": len(corpus_files()),
                "selftest_ok": _selftest(),
                "active_jobs": len(JOBS),
                "auth_enabled": bool(API_KEY),
            })
            return
        if route.startswith("/api/jobs/"):
            job_id = route[len("/api/jobs/"):]
            if not job_id or "/" in job_id:
                self._send_json({"error": "not found"}, status=404)
                return
            status = job_status(job_id)
            if status is None:
                self._send_json({"error": "no such job"}, status=404)
                return
            self._send_json(status)
            return
        if route == "/api/config":
            cfg = load_config()
            self._send_json({
                "host": cfg["host"],
                "port": cfg["port"],
                "stages": obfuscate.STAGES,
                "corpus_total": len(corpus_files()),
            })
            return
        if route == "/api/corpus":
            try:
                n = int(parse_qs(parsed.query).get("n", ["8"])[0] or 8)
            except ValueError:
                self._send_json({"error": "'n' must be an integer"}, status=400)
                return
            self._send_json(corpus_samples(n=min(n, 50)))
            return
        if route == "/api/obfuscate":
            self._send_json({"error": "use POST for /api/obfuscate"}, status=405)
            return
        if route == "/":
            self._send_file(WEBUI_DIR / "index.html")
            return

        # static files: stay inside WEBUI_DIR (no path traversal)
        candidate = (WEBUI_DIR / route.lstrip("/")).resolve()
        if candidate.is_file() and WEBUI_DIR.resolve() in candidate.parents:
            self._send_file(candidate)
        else:
            self._send_json({"error": "not found"}, status=404)

    def _do_POST(self):
        parsed = urlparse(self.path)
        route = parsed.path.rstrip("/")

        if route in ("/api/obfuscate", "/api/obfuscate/batch"):
            if not self._check_auth():
                return
            if not self._check_rate_limit():
                return
            payload, error = self._read_json_body()
            if error:
                self._send_json({"error": error}, status=400)
                return
            if route == "/api/obfuscate/batch":
                result, error = obfuscate_batch_api(payload)
                if error:
                    self._send_json({"error": error}, status=400)
                    return
                self._send_json(result)
                return
            # async job mode: validated again inside the worker
            if isinstance(payload, dict) and payload.get("async"):
                if not isinstance(payload.get("code"), str) or not payload["code"].strip():
                    self._send_json({"error": "'code' must be a non-empty string"},
                                    status=400)
                    return
                job_id = job_submit(payload)
                self._send_json({"job_id": job_id, "status": "pending"},
                                status=202)
                return
            result, error = obfuscate_api(payload)
            if error:
                self._send_json({"error": error}, status=400)
                return
            self._send_json(result)
            return

        self._send_json({"error": "not found"}, status=404)

    def log_message(self, fmt, *args):
        pass  # keep container logs clean


def main():
    try:
        cfg = load_config()
    except ValueError as exc:
        print(f"[-] invalid configuration: {exc}", file=sys.stderr)
        applog.error("config", f"invalid configuration: {exc}")
        raise SystemExit(2)

    applog.info("server", "starting",
                host=cfg["host"], port=cfg["port"],
                corpus=len(corpus_files()),
                auth=bool(API_KEY),
                rate_limit_per_min=RATE_LIMIT if RATE_LIMIT > 0 else "disabled")
    server = ThreadingHTTPServer((cfg["host"], cfg["port"]), ObfuscateHandler)
    print(f"[+] ObfuscateJS web UI + API on http://{cfg['host']}:{cfg['port']}")
    print(f"[+] Serving {WEBUI_DIR} | corpus: {len(corpus_files())} files in {DEADCODE_DIR}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
        applog.info("server", "stopped by keyboard interrupt")


if __name__ == "__main__":
    main()
