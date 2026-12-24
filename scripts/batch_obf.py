#!/usr/bin/env python3
"""Obfuscate every .js file in a directory via async jobs, in parallel."""
import glob, json, os, time, urllib.request

BASE = os.environ.get("OBF_BASE", "http://localhost:32552").rstrip("/")
KEY = os.environ.get("OBF_API_KEY", "")
H = {"Content-Type": "application/json", **({"X-API-Key": KEY} if KEY else {})}

def post(path, payload):
    req = urllib.request.Request(BASE + path, data=json.dumps(payload).encode(),
                                 headers=H, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())

def get(path):
    with urllib.request.urlopen(urllib.request.Request(BASE + path, headers=H), timeout=60) as r:
        return json.loads(r.read())

jobs = {}
for path in glob.glob("payloads/*.js"):
    resp = post("/api/obfuscate", {"code": open(path).read(), "seed": 7,
                                   "preset": "light", "async": True})
    jobs[resp["job_id"]] = path

while jobs:
    for job_id, path in list(jobs.items()):
        st = get(f"/api/jobs/{job_id}")
        if st["status"] in ("done", "failed"):
            del jobs[job_id]
            if st["status"] == "done":
                out = path.replace(".js", ".obf.js")
                open(out, "w").write(st["result"]["output"])
                print(f"{path} -> {out}")
            else:
                print(f"{path} FAILED: {st['error']}")
    time.sleep(0.3)
