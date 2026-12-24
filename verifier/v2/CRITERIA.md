# Acceptance Criteria v2 (supplements v1)

Extends v1 with checks for everything added in 2.1:

8. **New pipeline stages.** rename, flatten, numbers, stringarray, proxy,
   opaque all preserve execution semantics on the payload corpus (both
   engines) and in 200+ fuzzed programs; files using unsupported constructs
   are returned unchanged.
9. **CLI flags.** `--lint` prints findings and exits 0; `--verify` proves
   identical execution and exits 0, non-zero on mismatch.
10. **API 2.1.** auth (401 without key when OBF_API_KEY set), rate limiting
    (429 with Retry-After), batch (per-item errors, item cap), async jobs
    (202 -> done, 404 for unknown), health self-test, gzip when accepted,
    /openapi.json served.
11. **Web UI 2.1.** theme toggle, presets, hash routing, lint panel, service
    worker registration, drag-drop/open file loading, both engines still
    verify identical output.
12. **Property tests.** Hypothesis tests for the boundary scanner pass.
13. **Deployment.** systemd install creates a writable log dir; service
    healthy after restart; HTTPS path present in install script.
