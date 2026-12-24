# Verifier Index (append-only)

This folder holds the acceptance criteria and the run history for the ObfuscateJS
robustness + deployment task. One entry per version, newest at the bottom.

## v1 — 2026-12-24
Created after the initial code audit. Measures:
- Execution equivalence between original payloads and obfuscated output
  (Python pipeline and the browser JS port), across a corpus of 25 tricky
  payloads (unicode, template literals, regexes, comments, classes, async,
  ASI hazards, edge-case files) x seeds {0, 1, 42}.
- Line-based stages (comments/declarations/deadcode) applied directly to raw
  payloads with multi-line strings/comments/templates.
- Stage-order validation (clean errors, no tracebacks, no dropped connections).
- REST API error handling (malformed query params, invalid stage lists,
  invalid JSON, unicode round-trip, determinism, clamping).
- make_html safety (`</script>` breakout).
How to run: `python3 verifier/v1/harness.py` (local) then
`python3 verifier/v1/check_server.py` (needs a live server on the port it is
pointed at).

### Final status, 2026-12-24
All v1 criteria pass: harness 176/176 checks (incl. full-scale pipeline),
API checks 26/26 local and 26/26 against the deployed instance at
http://130.94.61.168:32552, pytest 166/166, fuzz 150 random programs with 0
failures, Playwright UI run 4/4 in both engines. Deployment verified:
systemd service enabled and healthy after restart. See `verifier/runs/` for
the full trajectory (baseline 29 failures to final green).

## v2 — 2026-12-24
Adds coverage for the 2.1 feature set: six parser-based stages (both
engines), CLI --lint/--verify, API auth/rate-limit/jobs/batch/gzip/openapi,
UI presets/hash/theme/lint/SW, Hypothesis property tests, deployment
hardening. Run everything: `python3 verifier/v1/harness.py --full`,
`python3 verifier/v1/check_server.py`, `python3 verifier/v1/fuzz.py
--count 200`, `python3 verifier/v1/ui_test.py`, `python3 -m pytest tests/ -q`.

### Final status v2, 2026-12-24
All v1 + v2 criteria pass: pytest 212/212 (incl. Hypothesis property tests),
harness 188/188 (both engines, all 13 stages, full-scale), API checks 33/33
local and 33/33 against the deployed v2.1 instance at
http://130.94.61.168:32552, fuzz 200 programs 0 failures, Playwright UI 9/9
(presets, theme, hash routing, lint panel, service worker, both engines).
Deployed with fixed installer (restart on reinstall); service healthy after
restart; structured logs at /opt/obfuscatejs/data/logs/app.log.

### Bug hunt, 2026-12-24
`verifier/v1/hunt.py` + `minimize.py` added. Found and fixed: param-default
rename bug, flatten TDZ bug on let/const bodies, unbounded generator
recursion, keep-alive desync on oversized bodies, unbounded rate-bucket
growth, missing UI API-key field. Documented the function-source-printing
limitation. Final: 4 hunt rounds (~740 programs) 0 bugs, 217 pytest, 188
harness, 33 API local + 33 remote, 250 fuzz, 9 UI - all green; deployed.

### UI remake (React workbench), 2026-12-24
The web UI was rebuilt as a React + TypeScript + Vite + Tailwind app
(`webapp/`, built into `webui/`). Same verified pipeline.js engine, new
three-pane workbench design (dark/light themes, lil-gui-style controls,
toasts, sandbox verify, PWA). UI test rewritten for the new DOM: 16 checks
local + remote smoke against the deployed instance. Full suite green: 218
pytest, 188 harness, 35 API, 120 fuzz, UI 16/16, remote 35/35.
