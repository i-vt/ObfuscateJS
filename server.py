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
import json
import os
import random
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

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
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}

# Request guards for the API.
MAX_BODY_BYTES = 2 * 1024 * 1024       # 2 MB request ceiling
MAX_CODE_BYTES = 512 * 1024            # 512 KB payload ceiling
MAX_DECLARATIONS = 20000
MAX_CAVES = 5000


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
    return {"host": host, "port": port}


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
        declarations = _int("declarations", 1500, 0, MAX_DECLARATIONS)
        caves = _int("caves", 420, 0, MAX_CAVES)
        string_ratio = _float("stringRatio", 0.8)
        comment_probability = _float("commentProbability", 0.15)
    except ValueError as exc:
        return None, str(exc)

    seed = payload.get("seed")
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
        return None, "'seed' must be an integer or null"

    output = obfuscate.run_pipeline(
        code,
        stages=stages or obfuscate.STAGES,
        seed=seed,
        declaration_count=declarations,
        cave_count=caves,
        string_ratio=string_ratio,
        comment_probability=comment_probability,
        deadcode_dir=str(DEADCODE_DIR),
    )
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
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self):
        """Parse the request body as JSON; returns (payload, error)."""
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return None, "empty request body"
        if length > MAX_BODY_BYTES:
            return None, "request body too large"
        try:
            return json.loads(self.rfile.read(length)), None
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None, "request body is not valid JSON"

    # -- routes -------------------------------------------------------
    def do_GET(self):
        parsed = urlparse(self.path)
        route = parsed.path.rstrip("/") or "/"

        if route == "/api/health":
            self._send_json({"status": "ok"})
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
            n = int(parse_qs(parsed.query).get("n", ["8"])[0] or 8)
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

    def do_POST(self):
        parsed = urlparse(self.path)
        route = parsed.path.rstrip("/")

        if route == "/api/obfuscate":
            payload, error = self._read_json_body()
            if error:
                self._send_json({"error": error}, status=400)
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
    cfg = load_config()
    server = ThreadingHTTPServer((cfg["host"], cfg["port"]), ObfuscateHandler)
    print(f"[+] ObfuscateJS web UI + API on http://{cfg['host']}:{cfg['port']}")
    print(f"[+] Serving {WEBUI_DIR} | corpus: {len(corpus_files())} files in {DEADCODE_DIR}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
