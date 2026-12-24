# SBOM

ObfuscateJS has **no third-party runtime dependencies**. The application
(server, pipeline stages, web UI) runs on the Python 3 standard library
(`http.server`, `json`, `base64`, `configparser`, `urllib`, `random`, `re`,
`ast`, `argparse`) and vanilla browser JavaScript.

| Component | Version | Added | Last verified | Reason | Scope |
|-----------|---------|-------|---------------|--------|-------|
| Python (runtime) | 3.11+ / 3.12+ | project start | 2026-12-24 | runs server + pipeline stages | all `*.py` |
| Node.js (dev/test only) | 18+ | project start | 2026-12-24 | executes obfuscated output in equivalence tests | `tests/` |
| pytest (dev/test only) | 7+ | project start | 2026-12-24 | test runner | `tests/` |
| Hypothesis (dev/test only) | 6+ | 2026-12-24 | 2026-12-24 | property-based scanner tests | `tests/test_property.py` |
| Chromium/Playwright (dev/test only) | bundled | 2026-12-24 | 2026-12-24 | browser end-to-end UI verification | `verifier/` |
| React + Vite + Tailwind (web UI build) | pinned in `webapp/package-lock.json` | 2026-12-24 | 2026-12-24 | workbench UI; builds to static files in `webui/` | `webapp/` |
| @fontsource/space-grotesk, @fontsource/jetbrains-mono (UI fonts) | pinned in lockfile | 2026-12-24 | 2026-12-24 | bundled UI + code typography (self-hosted, no CDN) | `webapp/src/index.css` |
| Caddy (optional, deploy only) | 2.x | 2026-12-24 | 2026-12-24 | automatic HTTPS when OBFUSCATE_DOMAIN is set | `deploy/install.sh` |
| Google Fonts "Space Mono" (UI font) | — | project start | 2026-12-24 | terminal-style web UI typography | `webui/index.html` |

Notes:
- UTC date 2026-12-24 corresponds to locale date 2026-12-24 (Americas/New_York).
- The runtime container image (`python:3.12-slim`) and the Debian host install
  need nothing beyond the entries above; tests skip automatically when Node is
  absent.
