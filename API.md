# API.md — ObfuscateJS REST API

Base URL in these examples: `http://localhost:32552` (default port from
`config.ini`; change it to your host). Every route speaks JSON. A machine
readable OpenAPI 3 description of the live server is always available at
`GET /openapi.json` — agents can self-configure from it.

Implementation: all routes live in `server.py` (stdlib only).

| Endpoint | Handler / function | Purpose |
|---|---|---|
| `GET /api/health` | `ObfuscateHandler._do_GET`, `server._selftest()` | readiness, version, cached pipeline self-test |
| `GET /api/config` | `_do_GET`, `server.load_config()` | host, port, stage list, corpus size |
| `GET /api/corpus?n=` | `_do_GET`, `server.corpus_samples()` | random dead-code snippets |
| `POST /api/obfuscate` | `_do_POST`, `server.obfuscate_api()` | run the pipeline (sync, async, or batched) |
| `POST /api/obfuscate/batch` | `_do_POST`, `server.obfuscate_batch_api()` | up to 25 payloads in one request |
| `GET /api/jobs/{id}` | `_do_GET`, `server.job_status()` | poll an async obfuscation job |

## Conventions

- **Determinism:** the same `code` + `seed` always produces the same output.
- **Errors are JSON:** every failure returns `{"error": "<message>"}` with a
  meaningful 4xx status; connections are never dropped. Messages name the
  offending field (e.g. `stage 'varsplit' requires stage 'chunks'`).
- **Auth:** if the server sets `OBF_API_KEY`, write endpoints require the
  header `X-API-Key: <key>` (GET endpoints stay open). Constant-time compare.
- **Rate limiting:** enabled by default (30/min per client IP, burst 60;
  tune via `OBF_RATE_LIMIT` / `OBF_RATE_BURST`, `0` disables). Throttled
  requests get `429` with a `Retry-After` seconds header.
- **CORS:** `/api/*` sends `Access-Control-Allow-Origin: *` and answers
  preflight `OPTIONS`, so browser-based agents can call it cross-origin.
- **Compression:** send `Accept-Encoding: gzip`; responses over 1 KB are gzipped.

## `GET /api/health`

```json
{
  "status": "ok",
  "version": "2.1.0",
  "uptime_s": 109,
  "corpus_total": 266,
  "selftest_ok": true,
  "active_jobs": 0,
  "auth_enabled": false
}
```

Check `selftest_ok` before driving the API in automation; `auth_enabled`
tells you whether you need `X-API-Key`.

## `GET /api/config`

```json
{
  "host": "0.0.0.0",
  "port": 32552,
  "stages": ["rename", "flatten", "numbers", "stringarray", "proxy", "opaque",
             "base64", "chunks", "varsplit", "strings", "comments",
             "declarations", "deadcode"],
  "corpus_total": 266
}
```

The `stages` list is authoritative — never hardcode stage names.

## `GET /api/corpus?n=8`

Random dead-code snippets plus corpus size. `n` is capped at 50 and must be
an integer (otherwise `400`).

```json
{ "snippets": ["var helper = function (xs) { ... };", "..."], "total": 266 }
```

## `POST /api/obfuscate`

Runs the pipeline server-side. Body fields (only `code` is required):

| Field | Type | Default | Limits / notes |
|---|---|---|---|
| `code` | string | — | required, non-empty; max 512 KB |
| `seed` | integer \| null | null (random) | fixed seed = reproducible output |
| `preset` | string | `"medium"` | `light` \| `medium` \| `heavy`; `light` also restricts stages to `base64, chunks, varsplit, strings` |
| `stages` | string[] | preset's set | subset of the stage list; `varsplit` requires `chunks` |
| `declarations` | number | preset's | 0–20000 (clamped) |
| `caves` | number | preset's | 0–5000 (clamped) |
| `stringRatio` | number | preset's | 0.0–1.0 (clamped) |
| `commentProbability` | number | preset's | 0.0–1.0 (clamped) |
| `async` | boolean | false | true → `202` with a `job_id`, poll `GET /api/jobs/{id}` |

Explicit fields always override the preset. For small payloads use
`{"preset": "light"}` — the UI-sized defaults (`medium`/`heavy`) multiply
output size by 100× or more.

Response `200`:

```json
{
  "output": "eval(decodeURIComponent(escape(atob(\"...\"))));",
  "stats": { "inputBytes": 21, "outputBytes": 1354 },
  "seed": 42
}
```

Async flow — submit with `"async": true`:

```
202  {"job_id": "0e398d19de988313", "status": "pending"}
GET /api/jobs/0e398d19de988313
     {"job_id": "...", "status": "running"}
     {"job_id": "...", "status": "done", "result": { "output": "...", "stats": {...}, "seed": 42 }}
     {"job_id": "...", "status": "failed", "error": "'code' must be a non-empty string"}
```

Jobs expire after 1 hour; unknown ids return `404`.

## `POST /api/obfuscate/batch`

Obfuscate up to 25 payloads in one request (counts once against the rate
limit). Each item takes the same fields as `/api/obfuscate` plus an optional
`name`. Per-item failures appear as `"error"` in that item only.

```json
{
  "items": [
    { "name": "a", "code": "console.log('a');", "seed": 1, "preset": "light" },
    { "name": "broken" },
    { "name": "b", "code": "console.log('b');", "seed": 2 }
  ]
}
```

```json
{
  "results": [
    { "index": 0, "name": "a", "output": "...", "stats": {...}, "seed": 1 },
    { "index": 1, "name": "broken", "error": "'code' must be a non-empty string" },
    { "index": 2, "name": "b", "output": "...", "stats": {...}, "seed": 2 }
  ]
}
```

More than 25 items → `400`. Invalid items do not fail the batch.

## Stages

Run order is fixed; disable stages you do not want. `base64 → chunks →
varsplit → strings` is the classic encoding chain; the parser-based stages
(`rename, flatten, numbers, stringarray, proxy, opaque`) run on the raw
payload first and skip files they cannot prove safe (the response is still
correct — the stage is a no-op).

| Stage | Effect |
|---|---|
| `rename` | scope-aware identifier mangling |
| `flatten` | control-flow flattening into dispatch loops |
| `numbers` | integer literal rewriting |
| `stringarray` | strings into a shuffled decoder array |
| `proxy` | alias `console`/`Math`/`JSON`/… |
| `opaque` | always-true predicate wrapping |
| `base64` | UTF-8-safe base64 eval wrapper |
| `chunks` | chunk-array IIFE |
| `varsplit` | one variable per chunk |
| `strings` | hex/unicode string escaping |
| `comments` | gibberish comments |
| `declarations` | injected unused variables |
| `deadcode` | never-executing code caves |

## Error contract

| Status | When |
|---|---|
| `400` | validation: bad JSON, empty code, bad types, unknown stage/preset, oversized body/payload |
| `401` | missing or wrong `X-API-Key` |
| `404` | unknown route or job id |
| `405` | `GET /api/obfuscate` (use POST) |
| `429` | rate limited; honor `Retry-After` |
| `5xx` | unexpected server error, always JSON |

## Limits

Request body 2 MB · `code` 512 KB · batch 25 items · declarations ≤ 20000 ·
caves ≤ 5000 · jobs live 1 h · `/api/corpus` n ≤ 50.

## Sample scripts

All scripts target `BASE` (default the local server; export `OBF_BASE` to
point elsewhere, e.g. `http://130.94.61.168:32552`). Every script retries
once on `429` using `Retry-After`, and sends `X-API-Key` only if you set it.

### curl quick reference

```bash
BASE=${OBF_BASE:-http://localhost:32552}

# readiness
curl -s $BASE/api/health

# obfuscate inline code (small, fast preset)
curl -s -X POST $BASE/api/obfuscate \
  -H 'Content-Type: application/json' \
  -d '{"code": "console.log(\"hello\");", "seed": 42, "preset": "light"}' \
  | python3 -c "import json,sys; print(json.load(sys.stdin)['output'])"

# obfuscate a file, save the result
curl -s -X POST $BASE/api/obfuscate \
  -H 'Content-Type: application/json' \
  -d "$(python3 -c "import json,sys; print(json.dumps({'code': open('payload.js').read(), 'seed': 1, 'preset': 'light'}))")" \
  | python3 -c "import json,sys; open('obfuscated.js','w').write(json.load(sys.stdin)['output'])"

# async job: submit, then poll
JOB=$(curl -s -X POST $BASE/api/obfuscate -H 'Content-Type: application/json' \
  -d '{"code": "var x = 1;", "async": true}' | python3 -c "import json,sys; print(json.load(sys.stdin)['job_id'])")
sleep 1
curl -s $BASE/api/jobs/$JOB
```

### Python (stdlib only — no pip install needed)

Also shipped as [`scripts/obfuscate_api.py`](scripts/obfuscate_api.py).

```python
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
```

### Node.js (18+, global fetch — no npm install needed)

Also shipped as [`scripts/obfuscate_api.mjs`](scripts/obfuscate_api.mjs).

```js
#!/usr/bin/env node
/* Obfuscate a JS file through the ObfuscateJS API.
 *
 * Usage: node obfuscate_api.mjs payload.js [obfuscated.js] --seed 42 --preset light
 * Env:   OBF_BASE (default http://localhost:32552), OBF_API_KEY
 */
const BASE = (process.env.OBF_BASE || "http://localhost:32552").replace(/\/$/, "");
const API_KEY = process.env.OBF_API_KEY || "";

const args = process.argv.slice(2);
const [input, outputArg] = args.filter((a) => !a.startsWith("--"));
const opt = (name, dflt) => {
  const i = args.indexOf("--" + name);
  return i !== -1 ? args[i + 1] : dflt;
};

async function call(path, payload, retries = 3) {
  const resp = await fetch(BASE + path, {
    method: payload ? "POST" : "GET",
    headers: { "Content-Type": "application/json", ...(API_KEY ? { "X-API-Key": API_KEY } : {}) },
    body: payload ? JSON.stringify(payload) : undefined,
  });
  if (resp.status === 429 && retries > 0) {
    await new Promise((r) => setTimeout(r, (+(resp.headers.get("retry-after") || 1)) * 1000));
    return call(path, payload, retries - 1);
  }
  const data = await resp.json();
  if (!resp.ok) throw new Error(`HTTP ${resp.status}: ${JSON.stringify(data)}`);
  return data;
}

const health = await call("/api/health");
if (!health.selftest_ok) throw new Error("server self-test failed");
if (health.auth_enabled && !API_KEY) throw new Error("server requires OBF_API_KEY");

const fs = await import("node:fs");
const body = await call("/api/obfuscate", {
  code: fs.readFileSync(input, "utf8"),
  seed: opt("seed", null) === null ? null : Number(opt("seed")),
  preset: opt("preset", "light"),
  ...(opt("stages") ? { stages: opt("stages").split(",") } : {}),
});

const outPath = outputArg || input.replace(/\.js$/, "") + ".obf.js";
fs.writeFileSync(outPath, body.output);
console.log(`wrote ${outPath}: ${body.stats.inputBytes} -> ${body.stats.outputBytes} bytes (seed=${body.seed})`);
```

### Async batch (Python): many files at once

Also shipped as [`scripts/batch_obf.py`](scripts/batch_obf.py).

```python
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
```

## Proving equivalence

The server deliberately never executes submitted code, so there is no
`/api/verify`. To prove an obfuscated payload behaves identically, run both
under Node locally (used by the project's own test suite):

```bash
node payload.js > /tmp/a.txt && node obfuscated.js > /tmp/b.txt && diff /tmp/a.txt /tmp/b.txt \
  && echo "EQUIVALENT"
```

The bundled `verifier/` harness (`verifier/v1/harness.py`) runs this check
across a corpus of adversarial payloads for both pipeline engines.
