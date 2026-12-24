# Acceptance Criteria v1

A verifier run PASSES only if all of the following hold:

1. **Equivalence (default pipeline).** For every payload in
   `verifier/v1/payloads/` and every seed in {0, 1, 42}, the output of the
   default 7-stage pipeline executes under Node with stdout byte-identical to
   the original payload, and exit code 0 (when the original exits 0).
   Checked for both the Python pipeline (`obfuscate.run_pipeline`) and the
   browser port (`webui/pipeline.js` via Node).
2. **Equivalence (line-based stages on raw code).** Running
   AddRandomComments, AddRandomDeclarations, AddDeadCode directly on raw
   payloads (including multi-line template literals, block comments, and
   line-continuation strings) never changes program output.
3. **Stage-order safety.** Any stage list missing a prerequisite (varsplit
   without chunks) or containing unknown names is rejected with a clean,
   human-readable error. No Python tracebacks, no dropped HTTP connections.
4. **API robustness.** Malformed requests (bad JSON, bad `n`, invalid types,
   wrong stage lists) get a JSON 4xx response, never a connection drop.
   Unicode payloads obfuscate and execute identically. Seeded runs are
   deterministic. Counts are clamped, not erroring.
5. **make_html safety.** Embedding output that contains `</script>` produces
   an HTML page where the sequence cannot break out of the script tag.
6. **Regression.** The existing pytest suite (`python3 -m pytest tests/ -q`)
   still passes after every change.
7. **Deployment.** The server runs on the target host, all API routes respond
   as above against the deployed instance, and the service survives a restart.

Failures are fixed and the verifier is re-run until a run records all checks
passing. Every run is logged under `verifier/runs/` with timestamp, command,
exit code, and failure details.
