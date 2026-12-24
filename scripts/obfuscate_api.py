#!/usr/bin/env python3
"""Obfuscate a JS file through the ObfuscateJS API.

Usage: python3 obfuscate_api.py payload.js [obfuscated.js] [--seed N]
       [--preset light|medium|heavy] [--stages base64,chunks]
Environment: OBF_BASE (default http://localhost:32552), OBF_API_KEY.
"""
import argparse, json, os, sys, time, urllib.error, urllib.request

BASE = os.environ.get("OBF_BASE", "http://localhost:32552").rstrip("/")
API_KEY = os.environ.get("OBF_API_KEY", "")


def call(path, payload=None, method=None, retries=3):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method or ("POST" if data else "GET"),
        headers={"Content-Type": "application/json", **({"X-API-Key": API_KEY} if API_KEY else {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        if exc.code == 429 and retries > 0:          # honor Retry-After
            time.sleep(float(exc.headers.get("Retry-After", "1")))
            return call(path, payload, method, retries - 1)
        body = exc.read().decode()[:300]
        raise SystemExit(f"HTTP {exc.code}: {body}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input"); ap.add_argument("output", nargs="?")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--preset", default="light", choices=["light", "medium", "heavy"])
    ap.add_argument("--stages", help="comma-separated stage list")
    a = ap.parse_args()

    health = call("/api/health")[1]
    if not health.get("selftest_ok"):
        raise SystemExit("server self-test failed; refusing to run")
    if health.get("auth_enabled") and not API_KEY:
        raise SystemExit("server requires OBF_API_KEY")

    payload = {"code": open(a.input, encoding="utf-8").read(),
               "seed": a.seed, "preset": a.preset}
    if a.stages:
        payload["stages"] = a.stages.split(",")
    status, body = call("/api/obfuscate", payload)

    out_path = a.output or a.input.replace(".js", "") + ".obf.js"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(body["output"])
    print(f"wrote {out_path}: {body['stats']['inputBytes']} -> "
          f"{body['stats']['outputBytes']} bytes (seed={body['seed']})")


if __name__ == "__main__":
    main()
