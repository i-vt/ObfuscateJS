"""API robustness checks v1. Starts a live server on an ephemeral port and
hammers it with malformed/edge-case requests. Every bad request must get a
JSON 4xx - never a dropped connection.

Usage: python3 verifier/v1/check_server.py   (run from the project root)
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import server  # noqa: E402

failures = []
passes = 0


def log(ok, label, detail=""):
    global passes
    if ok:
        passes += 1
    else:
        failures.append(label)
        print(f"FAIL {label}\n     {detail[:500]}")


def req(base, path, payload=None, raw=None, timeout=30):
    """Returns (status, parsed_json_or_None). None status = dropped connection."""
    data = raw if raw is not None else (
        json.dumps(payload).encode() if payload is not None else None)
    r = urllib.request.Request(
        base + path, data=data,
        headers={"Content-Type": "application/json"} if data else {},
        method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            raw = resp.read()
            try:
                return resp.status, json.loads(raw)
            except (json.JSONDecodeError, UnicodeDecodeError):
                return resp.status, raw  # non-JSON body (static files)
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read())
        except Exception:
            return exc.code, None
    except Exception as exc:
        return None, f"DROPPED: {type(exc).__name__}: {exc}"


def node_run(code, timeout=120):
    fd, path = tempfile.mkstemp(suffix=".js")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(code)
        r = subprocess.run(["node", path], capture_output=True, text=True,
                           timeout=timeout)
        return r.returncode, r.stdout
    finally:
        os.unlink(path)


def req_raw_headers(base, path, timeout=30):
    """GET returning (status, headers-dict, body) for header assertions."""
    try:
        with urllib.request.urlopen(base + path, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def main():
    remote = os.environ.get("OBF_CHECK_BASE")
    srv = None
    t = None
    if remote:
        base = remote.rstrip("/")
        print(f"checking remote instance {base}")
    else:
        srv = ThreadingHTTPServer(("127.0.0.1", 0), server.ObfuscateHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
    uni = ('var s = "中文 \U0001F600 héllo";\n'
           "console.log(s);\n"
           "console.log(`tpl ${s} end`);\n")

    try:
        # malformed query param must be a 400, not a dropped connection
        st, body = req(base, "/api/corpus?n=abc")
        log(st == 400 and isinstance(body, dict) and "error" in body,
            "corpus n=abc", f"status={st} body={body!r}"[:300])
        st, body = req(base, "/api/corpus?n=999999")
        log(st == 200 and len(body["snippets"]) <= 50, "corpus n huge",
            f"status={st} count={len(body.get('snippets', [])) if isinstance(body, dict) else body}")

        # invalid stage orders -> 400
        for stages, label in [(["varsplit"], "varsplit only"),
                              (["bogus"], "bogus stage"),
                              ("base64", "stages not a list"),
                              (["base64", "varsplit"], "base64->varsplit")]:
            st, body = req(base, "/api/obfuscate", {"code": "console.log(1);", "stages": stages})
            log(st == 400 and isinstance(body, dict) and "error" in body,
                f"stages {label}", f"status={st} body={str(body)[:200]}")

        # validation errors
        for payload, label in [({}, "no code"), ({"code": ""}, "empty code"),
                               ({"code": 123}, "code not str"),
                               ({"code": "x", "seed": "42"}, "seed str"),
                               ({"code": "x", "seed": True}, "seed bool"),
                               ({"code": "x", "declarations": "many"}, "decl str")]:
            st, body = req(base, "/api/obfuscate", payload)
            log(st == 400 and isinstance(body, dict) and "error" in body,
                f"validate {label}", f"status={st} body={str(body)[:200]}")

        # bad JSON / empty body
        st, body = req(base, "/api/obfuscate", raw=b"{not json")
        log(st == 400 and isinstance(body, dict), "bad json", f"status={st}")
        st, body = req(base, "/api/obfuscate", raw=b"")
        log(st == 400 and isinstance(body, dict), "empty body", f"status={st}")

        # routing
        st, _ = req(base, "/api/obfuscate")
        log(st == 405, "GET obfuscate 405", f"status={st}")
        st, _ = req(base, "/api/nope", {"x": 1})
        log(st == 404, "POST unknown 404", f"status={st}")
        st, body = req(base, "/api/health")
        log(st == 200 and body.get("status") == "ok", "health", f"{st} {body}")
        st, body = req(base, "/api/config")
        log(st == 200 and "stages" in body, "config", f"{st} {str(body)[:150]}")

        # unicode round trip + equivalence under node
        st, body = req(base, "/api/obfuscate",
                       {"code": uni, "seed": 9, "declarations": 30, "caves": 4})
        log(st == 200, "unicode obfuscate 200", f"status={st} {str(body)[:150]}")
        if st == 200:
            obf = body["output"]
            rc_o, out_o = node_run(uni)
            rc_x, out_x = node_run(obf)
            log(rc_x == rc_o == 0 and out_x == out_o,
                "unicode equivalence",
                f"rc={rc_x}/{rc_o} match={out_x == out_o} out={out_x[:120]!r}")

        # determinism
        p = {"code": "console.log('det');", "seed": 5, "declarations": 10, "caves": 2}
        _, a = req(base, "/api/obfuscate", p)
        _, b = req(base, "/api/obfuscate", p)
        log(a["output"] == b["output"], "determinism", "")

        # clamping
        st, body = req(base, "/api/obfuscate",
                       {"code": "var q=1;", "declarations": 10**9, "caves": -50,
                        "seed": 1, "stages": ["base64", "declarations"]})
        log(st == 200 and body["output"].count("var ") <= server.MAX_DECLARATIONS + 5,
            "clamping", f"status={st}")
        # ratio clamped not error
        st, body = req(base, "/api/obfuscate", {"code": "var q=1;", "stringRatio": 2})
        log(st == 200, "ratio clamp", f"status={st}")

        # static + traversal
        st, body = req(base, "/")
        log(st == 200 and isinstance(body, dict) is False, "index 200", f"{st}")
        st, _ = req(base, "/../Dockerfile")
        log(st == 404, "traversal 404", f"{st}")
        st, body = req(base, "/pipeline.js")
        log(st == 200, "static pipeline.js", f"{st}")
        st, body = req(base, "/manifest.webmanifest")
        log(st == 200, "static manifest", f"{st}")
        # hashed bundle referenced by index.html must be served
        import re
        st, body = req(base, "/")
        if isinstance(body, bytes):
            m = re.search(rb'(?:src|href)="(\./assets/[^"]+)"', body)
            if m:
                st2, _ = req(base, "/" + m.group(1).decode().removeprefix("./"))
                log(st2 == 200, "hashed bundle served", f"{st2}")
            else:
                log(False, "hashed bundle served", "no asset reference in index.html")
        else:
            log(False, "hashed bundle served", f"unexpected body type {type(body)}")
        st, body = req(base, "/openapi.json")
        log(st == 200 and isinstance(body, dict) and "paths" in body,
            "openapi spec", f"{st}")

        # 2.1 endpoints: health fields
        st, body = req(base, "/api/health")
        log(st == 200 and body.get("selftest_ok") is True and "version" in body,
            "health selftest", f"{st} {str(body)[:160]}")

        # agent ergonomics: preset bundles
        st, body = req(base, "/api/obfuscate", {"code": "var z=1;" * 20, "seed": 1, "preset": "light"})
        log(st == 200 and body.get("stats", {}).get("outputBytes", 10**9) < 20000,
            "preset light small output", f"{st} {str(body.get('stats'))[:120]}")
        st, body = req(base, "/api/obfuscate", {"code": "var z=1;", "preset": "paranoid"})
        log(st == 400 and "preset" in str(body.get("error", "")), "invalid preset 400", f"{st}")
        st, body_full = req(base, "/api/obfuscate", {"code": "var z=1;" * 10, "seed": 1, "preset": "heavy"})
        st2, body_small = req(base, "/api/obfuscate", {"code": "var z=1;" * 10, "seed": 1, "preset": "heavy", "declarations": 3, "caves": 2})
        full_b = body_full.get("stats", {}).get("outputBytes", 0) if st == 200 else 0
        small_b = body_small.get("stats", {}).get("outputBytes", 0) if st2 == 200 else 0
        log(st == 200 and st2 == 200 and 0 < small_b < full_b // 3,
            "explicit overrides preset", f"full={full_b} small={small_b}")

        # CORS: preflight + response headers
        try:
            r = urllib.request.Request(base + "/api/obfuscate", method="OPTIONS",
                                       headers={"Origin": "https://agent.example",
                                                "Access-Control-Request-Method": "POST"})
            with urllib.request.urlopen(r, timeout=10) as resp:
                ok = resp.status == 204 and resp.headers.get("Access-Control-Allow-Origin") == "*"
        except urllib.error.HTTPError as e:
            ok = e.code == 204 and e.headers.get("Access-Control-Allow-Origin") == "*"
        log(ok, "CORS preflight", "")
        st, hdr, body = req_raw_headers(base, "/api/health")
        log(hdr.get("Access-Control-Allow-Origin") == "*", "CORS response header", "")

        # batch endpoint
        st, body = req(base, "/api/obfuscate/batch",
                       {"items": [{"name": "ok", "code": "var q=1;", "seed": 1},
                                  {"name": "bad"}]})
        log(st == 200 and body["results"][0].get("output")
            and "error" in body["results"][1], "batch", f"{st} {str(body)[:160]}")
        st, body = req(base, "/api/obfuscate/batch",
                       {"items": [{"code": "var q=1;"}] * 30})
        log(st == 400, "batch cap", f"{st}")

        # async job lifecycle
        st, body = req(base, "/api/obfuscate",
                       {"code": "var j=1;", "async": True, "seed": 3})
        log(st == 202 and "job_id" in body, "job 202", f"{st}")
        jid = body.get("job_id")
        job = None
        for _ in range(30):
            st, job = req(base, f"/api/jobs/{jid}")
            if st == 200 and job.get("status") in ("done", "failed"):
                break
            time.sleep(0.2)
        log(st == 200 and job.get("status") == "done"
            and bool(job.get("result", {}).get("output")), "job done", f"{st}")
        st, _ = req(base, "/api/jobs/no-such-job")
        log(st == 404, "job 404", f"{st}")
    finally:
        if srv is not None:
            srv.shutdown()
            t.join(timeout=5)

    print(f"\n{'='*60}\nAPI: PASSED {passes} checks, {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
