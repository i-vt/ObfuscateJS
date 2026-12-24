# ObfuscateJS
ObfuscateJS is a multi-step JavaScript obfuscation toolkit designed to transform clean, readable JS into heavily distorted and unreadable code. It uses a layered pipeline of parser-based transforms (identifier renaming, control-flow flattening, string arrays, opaque predicates), base64 encoding, chunking, string escaping, and injected dead code to maximize entropy and minimize human readability. This project is perfect for those who want to experiment with advanced JS obfuscation techniques or protect their scripts from reverse engineering.

## Pipeline stages

| # | Stage | Script | What it does |
|---|-------|--------|--------------|
| 1 | `rename` | `RenameIdentifiers.py` | Scope-aware renaming of local identifiers to seeded opaque names |
| 2 | `flatten` | `FlattenControlFlow.py` | Flattens function bodies into switch-dispatch state machines |
| 3 | `numbers` | `NumberObfuscate.py` | Rewrites integer literals as equivalent seeded expressions |
| 4 | `stringarray` | `StringArray.py` | Moves string literals into a shuffled array behind a decoder function |
| 5 | `proxy` | `GlobalProxy.py` | Routes `console`, `Math`, `JSON`, ... through seeded alias variables |
| 6 | `opaque` | `OpaqueWrap.py` | Wraps statements in always-true opaque predicates |
| 7 | `base64` | `JsToBase64.py` | Wraps the payload in `eval(decodeURIComponent(escape(atob("..."))))` (the escape/decode round trip keeps UTF-8 payloads intact, since atob alone decodes to a Latin-1 byte string) |
| 8 | `chunks` | `AtobToChunks.py` | Re-encodes and splits the payload into a random chunk array inside an IIFE |
| 9 | `varsplit` | `AtobChunkVariableSplitter.py` | Gives every chunk its own randomly named variable |
| 10 | `strings` | `StringEscaper.py` | Rewrites string literals as random `\xHH` / `\uHHHH` escapes |
| 11 | `comments` | `AddRandomComments.py` | Inserts gibberish comments, especially above functions |
| 12 | `declarations` | `AddRandomDeclarations.py` | Injects N random unused variable declarations |
| 13 | `deadcode` | `AddDeadCode.py` | Injects never-executing code caves mined from `./deadcode` |

Stages 1-6 are parser-based: they tokenize the payload, build a scope tree,
and refuse (return the payload unchanged) on constructs they cannot prove
safe - classes, destructuring, `eval`, `with`, generators, `async`,
`import`/`export`. The lint stage (`--lint` / `JsLint.py`) explains what was
skipped. Every stage accepts `--file/-f` or `--code/-c`, optional
`--output/-o`, and `--seed` for reproducible output.

```mermaid
flowchart LR
    A[Payload] --> R[rename]
    R --> F[flatten]
    F --> N[numbers]
    N --> SA[stringarray]
    SA --> P[proxy]
    P --> OP[opaque]
    OP --> B64[base64]
    B64 --> CH[chunks]
    CH --> VS[varsplit]
    VS --> STR[strings]
    STR --> CM[comments]
    CM --> D[declarations]
    D --> DC[deadcode]
    DC --> OUT[Obfuscated output]
```

```mermaid
flowchart TB
    subgraph Browser
        UI[React workbench - webui/] --> PJ[pipeline.js browser engine]
    end
    subgraph Server["server.py (stdlib only)"]
        API["REST API - /api/obfuscate, batch, jobs"] --> PP[Python pipeline - obfuscate.py]
        PP --> CORPUS[(deadcode corpus)]
    end
    UI -->|"POST /api/obfuscate"| API
    PJ -. same stages, JS port .- PP
```

Useful runner options:
```
python3 obfuscate.py --file payload.js -o out.js --seed 42 \
    --declarations 1500 --caves 420 \
    --lint      # explain stage-restricted constructs before running
    --verify    # execute original and obfuscated with node, compare output
```

## Usage

### One command (new, recommended)
```bash
python3 obfuscate.py --file main_payload.js -o obfuscated.js --seed 42 \
    --declarations 1500 --caves 420
```
Per-stage byte sizes and entropy are printed as it runs. Useful options:
```
--skip strings comments     # skip stages by name
--seed 42                   # fully reproducible output
--string-ratio 0.8          # fraction of strings to escape
--comment-probability 0.15  # per-line comment probability
--deadcode-dir ./deadcode   # corpus directory for code caves
```

### Classic chained commands
```
python3 JsToBase64.py --file main_payload.js > 2.js;
python3 AtobToChunks.py --file 2.js > 3.js;
python3 AtobChunkVariableSplitter.py --file 3.js > 4.js;
python3 StringEscaper.py --file 4.js > 4b.js;
python3 AddRandomComments.py --file 4b.js > 5.js;
python3 AddRandomDeclarations.py --file 5.js --count 1500 > 6.js;
python3 AddDeadCode.py --file 6.js --caves 420 > 7.js;
cp 7.js replacement.js;
python3 make_html.py --output obf_test_page.html
```
Every stage accepts `--file/-f` or `--code/-c`, optional `--output/-o`, and `--seed` for reproducible output.

### Measuring entropy
```
python3 entropy.py replacement.js --compare main_payload.js   # cross-platform
./entropy.sh replacement.js                                   # original bash version
```

## Web UI
A React + TypeScript + Vite + Tailwind workbench (`webapp/` builds into `webui/`)
runs the entire pipeline **client-side** (`webui/pipeline.js` is the full JS port
of every Python stage, loaded as a global and driven by the app). The interface:

- three-pane workbench: action rail, control sidebar, dual editors with line numbers
- per-stage toggles with live progress during runs, parameter sliders, presets
  (light / medium / heavy + saveable custom), seed, engine toggle
  (browser / server) with API-key field, live byte/entropy stats, cursor position
- **Verify** executes the original and the obfuscated payload in sandboxed
  iframes and proves their console output matches
- **Presets & shareable URLs** - full parameter state lives in the location hash
- **Files** - open, drag-and-drop, or paste `.js` files; multiple files are
  bundled and obfuscated together
- **Input linting** - payload warnings shown next to the editor
- **Themes** - dark and light, following `prefers-color-scheme` until overridden
- **PWA** - installable, service worker caches the shell for offline use of the
  browser engine
- keyboard: `Ctrl/Cmd+Enter` runs the pipeline; responsive down to 375px with an
  overlay control drawer

Rebuild after changing the UI:

```bash
cd webapp && npm ci && npm run build && cp -r dist/* ../webui/
```

Screenshots:

| Dark | Light |
|---|---|
| ![ObfuscateJS workbench, dark theme](docs/images/ui-dark.png) | ![ObfuscateJS workbench, light theme](docs/images/ui-light.png) |

Mobile (375px, control drawer open):

![ObfuscateJS on a 375px viewport](docs/images/ui-mobile.png)

The design tokens, component specs, and interaction rules for the interface
are documented in [DESIGN-SYSTEM.md](DESIGN-SYSTEM.md).

```
python3 server.py          # http://localhost:32552
```
`server.py` is zero-dependency (stdlib only): it serves the static UI and the REST
API. The port defaults to **32552** and is configured in `config.ini`
(`[server] port = ...`) or overridden by `OBFUSCATE_PORT`. Startup validates the
configuration and fails fast with the offending variable named.

## REST API
Full endpoint reference, parameter tables, error contract, and runnable
sample scripts (curl / Python / Node / async batch) live in **[API.md](API.md)**;
the scripts also ship under [`scripts/`](scripts/). A machine-readable spec is
served at `/openapi.json`.

Quick example:
```
curl -X POST http://localhost:32552/api/obfuscate \
    -H 'Content-Type: application/json' \
    -d '{"code": "console.log(\"hi\");", "seed": 42, "preset": "light"}'
```
| Method | Route | Description |
|--------|-------|-------------|
| GET | `/api/health` | status, version, uptime, corpus size, cached pipeline self-test |
| GET | `/api/config` | host, port, stage list, corpus size |
| GET | `/api/corpus?n=8` | random dead-code snippets + corpus size |
| GET | `/api/jobs/{id}` | poll an async obfuscation job |
| GET | `/openapi.json` | OpenAPI 3 spec for automation |
| POST | `/api/obfuscate` | run the pipeline server-side |
| POST | `/api/obfuscate/batch` | obfuscate up to 25 payloads in one request |

`POST /api/obfuscate` body (all fields except `code` optional):
```json
{"code": "console.log('hi');", "seed": 42, "preset": "light",
 "stages": ["base64", "chunks"], "declarations": 1500, "caves": 420,
 "stringRatio": 0.8, "commentProbability": 0.15, "async": false}
```
`preset` (`light` / `medium` / `heavy`, default `medium`) bundles the count
parameters for convenience; `light` also restricts stages to the classic
encoding stages. Explicit fields always override the preset - for small
payloads, `{"preset": "light"}` keeps outputs small instead of the UI-sized
defaults.
Set `"async": true` (or submit large work) to get `202 {"job_id": ...}` back;
poll `GET /api/jobs/{id}` for `pending → running → done|failed`. Batch runs
each item independently and returns per-item errors. Responses are gzipped
when the client sends `Accept-Encoding: gzip`.

Security and limits:
- CORS: all `/api/*` routes send `Access-Control-Allow-Origin: *` and answer
  preflight `OPTIONS` requests, so browser-based agents can call the API
  cross-origin. The API never uses cookies, so `*` is safe.
- Set `OBF_API_KEY` to require the `X-API-Key` header on write endpoints (GET stays open).
- `OBF_RATE_LIMIT` / `OBF_RATE_BURST` control per-client token-bucket throttling (default 30/min, burst 60; 0 disables).
- Counts are clamped (`declarations` ≤ 20000, `caves` ≤ 5000), payloads over 512 KB and bodies over 2 MB are rejected.
- Structured JSON logs (UTC + local timestamps) go to `./data/logs/app.log`; size-based rotation via `OBF_LOG_MAX_MB` / `OBF_LOG_KEEP`.
- Malformed requests get JSON 4xx responses; unexpected errors get a JSON 500 - connections are never dropped.

Example:
```
curl -X POST http://localhost:32552/api/obfuscate \
    -H 'Content-Type: application/json' \
    -d '{"code": "console.log(\"hi\");", "seed": 42}'
```

## Docker
```
docker build -t obfuscatejs:latest .
docker run --rm -p 32552:32552 obfuscatejs:latest     # web UI + API on :32552
```
The image is based on `python:3.12-slim`, installs nothing (stdlib only), and runs
as an unprivileged user with a `/api/health` healthcheck. CLI stages work too:
```
docker run --rm -v "$PWD:/work" obfuscatejs:latest \
    python3 obfuscate.py --file /work/payload.js -o /work/obfuscated.js --seed 42
```
`docker-compose.yml` is included as a convenience (`docker compose up --build`).

### Helper scripts
| Script | What it does |
|--------|--------------|
| `bash start.sh` | Builds the image if missing and (re)starts the `obfuscatejs` container on the configured port (`--build` forces a rebuild) |
| `bash test.sh` | Builds the `test` image target (adds pytest + Node) and runs the **entire suite inside Docker**; extra args are forwarded to pytest |
| `sudo bash install.sh` | Installs to `/opt/obfuscatejs`, registers and enables a **systemd service**, and starts it - the container survives reboots via `Restart=always` + `--restart unless-stopped` |

Uninstall: `sudo systemctl disable --now obfuscatejs && sudo rm /etc/systemd/system/obfuscatejs.service && sudo rm -rf /opt/obfuscatejs`

### Suggested tags
| Tag | When to use |
|-----|-------------|
| `obfuscatejs:latest` | Mutable pointer to the current stable release |
| `obfuscatejs:2.1.0` | Immutable semantic-version release (REST API + scripts) |
| `obfuscatejs:2.1`, `obfuscatejs:2` | Floating minor/major tags that track compatible releases |
| `obfuscatejs:test` | Test image built from the `test` target (pytest + Node inside) |
| `obfuscatejs:git-<short-sha>` | CI builds, e.g. `obfuscatejs:git-3c8e5f1` |
| `ghcr.io/<owner>/obfuscatejs:<tag>` | Same tags prefixed when pushing to a registry |

Build once, tag many:
```
docker build -t obfuscatejs:2.1.0 -t obfuscatejs:2.1 -t obfuscatejs:2 -t obfuscatejs:latest .
```

## Running the tests
The project ships with a pytest suite covering every stage, the JS pipeline port,
the REST API, config loading, and the web server - including Node.js
execution-equivalence checks that prove the obfuscated output behaves identically
to the original payload:
```
pip install pytest
python3 -m pytest tests/
```
Or run the entire suite **inside Docker** (test image includes pytest + Node):
```
bash test.sh
```
Tests that execute JavaScript require a `node` binary; they are skipped automatically
when Node is not installed (the Docker test target installs Node, so nothing skips there).

## Side notes
- `JsToBase64` is a prerequisite for `AtobToChunks`
- `AtobToChunks` is a prerequisite for `AtobChunkVariableSplitter` to work
- `varsplit` without `chunks` is rejected with a clear error (in the CLI, the
  API, and the browser pipeline)
- `AddDeadCode` mines JS files from `./deadcode` (the more the better); if the
  corpus is missing or empty it falls back to built-in snippets instead of crashing,
  and corpus files that do not parse (unbalanced brackets) are skipped
- The comment, declaration, and dead-code stages only inject lines at boundaries
  where a new line cannot change the program: never inside a multi-line template
  literal, string, block comment, or template expression, and never where ASI
  could merge the injected line into a neighbouring statement

Payload notes:
- Non-ASCII source is fully supported; the base64 stages round-trip UTF-8 and the
  string escaper never touches non-ASCII characters (a `\x` escape reads exactly
  two hex digits in JS, so escaping them would corrupt the string)
- Payloads are executed through `Function(...)`, so static `import`/`export`
  declarations and shebang lines are not supported (same restriction as `eval`)
- Code that prints its own function sources (`console.log(someFunction)`,
  `fn.toString()`) sees the *obfuscated* source after transformation. That is
  inherent: the source text is the payload. No obfuscator can preserve it.

## Changelog

### 2.1

Parser-based stages in both engines (identifier renaming, control-flow
flattening, number rewriting, string arrays, global proxying, opaque
predicates), with an input linter and `--lint` / `--verify` runner flags.
Payloads with non-ASCII text run correctly end to end.

The comment, declaration, and dead-code stages inject lines only at
boundaries verified by the line scanner, so multi-line template literals,
strings, and block comments stay intact. Un-runnable stage orders and
unknown stage names fail with a clear message instead of a traceback.

API: optional `X-API-Key` authentication, per-client rate limiting, async
job endpoints, a batch endpoint, gzip responses, an OpenAPI spec, a
self-testing health endpoint, structured rotating logs, startup config
validation, and `preset` bundles (`light` / `medium` / `heavy`). All
`/api/*` routes send CORS headers and answer preflight requests.

Web UI: rebuilt as a React + TypeScript + Vite + Tailwind workbench with
dual editors, stage toggles with progress, presets, shareable hash URLs,
file open and drag-and-drop, input linting, dark and light themes, sandbox
verification, and offline use as an installable PWA.

Deployment: native Debian install scripts with optional HTTPS through
Caddy (`OBFUSCATE_DOMAIN`), a GitHub Actions CI workflow, and
Hypothesis-based property tests.

### 2.0

REST API (`POST /api/obfuscate`, `GET /api/config`) with validation,
seeding, and clamping; browser and server engine toggle in the web UI;
`config.ini` with environment overrides; Docker packaging (slim image,
unprivileged user, healthcheck, compose file); `test.sh`, `start.sh`, and
`install.sh` helpers; browser port of the full pipeline in
`webui/pipeline.js`; sandboxed equivalence verification in the web UI;
`StringEscaper.py` stage; single-command runner `obfuscate.py` with
`--seed` and `--skip`; cross-platform `entropy.py`; pytest suite with
Node execution-equivalence checks.

### 1.x

`AddDeadCode` falls back to built-in snippets when the corpus directory is
missing or empty. `AddRandomDeclarations` and `AddDeadCode` honor
`--count` and `--caves` exactly and inject unique names.
`AtobChunkVariableSplitter` locates the chunk array by pattern and does
not evaluate its input. `make_html.py` is a CLI with
`--template`, `--replacement`, and `--output`.

Mad respect to [paopao2](https://github.com/paopao2/leetcode-js/tree/master) for his repo of JS leetcode, I have added snippets of homie's code.
