"""Browser end-to-end test for the React workbench UI.

Covers: pipeline run + sandbox verify in both engines, theme toggle, presets,
hash routing, lint panel, file loading, keyboard shortcut, mobile drawer,
toasts, and zero console errors / 404s.
"""
import os
import sys
import threading
from http.server import ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

PAYLOAD = """// untested-style payload
var re = /['"]pick['"]/;
var t = `line one ${1 + 1}
line two "quoted" \\u{1F600} 中文`;
console.log(JSON.stringify(t));
console.log("unicode: héllo 中文 \\u{1F600}");
console.log(re.test("'pick'"));
"""

failures = []


def check(ok, label, detail=""):
    print(("PASS " if ok else "FAIL ") + label + (f" - {detail}" if detail and not ok else ""))
    if not ok:
        failures.append(label)


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), server.ObfuscateHandler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    shot_dir = os.path.join(ROOT, "verifier", "runs")

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 900},
                                    color_scheme="dark")
            console_errors = []
            failed_requests = []
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: console_errors.append(str(e)))
            page.on("requestfailed", lambda r: failed_requests.append(r.url))
            page.on("response", lambda r: failed_requests.append(str(r.status)) if r.status >= 400 else None)

            page.goto(base, wait_until="domcontentloaded")
            page.wait_for_selector("[data-testid='input-editor'] textarea", timeout=15000)
            page.wait_for_timeout(400)

            # 1. fill payload and run (browser engine)
            page.locator("[data-testid='input-editor'] textarea").fill(PAYLOAD)
            page.keyboard.press("Control+Enter")
            page.wait_for_function(
                "document.querySelector('[data-testid=\"verdict\"]') && "
                "(document.querySelector('[data-testid=\"verdict\"]').textContent.includes('complete') || "
                " document.querySelector('[data-testid=\"verdict\"]').textContent.includes('error'))",
                timeout=30000)
            out = page.locator("[data-testid='output-editor'] textarea").input_value()
            check(len(out) > len(PAYLOAD) * 5, "browser engine produced output", f"len={len(out)}")
            page.screenshot(path=os.path.join(shot_dir, "ui_desktop_dark.png"))

            # 2. verify equivalence
            page.get_by_role("button", name="Verify equivalence in a sandbox").click()
            page.wait_for_function(
                "document.querySelector('[data-testid=\"verdict\"]').textContent.includes('identical') || "
                "document.querySelector('[data-testid=\"verdict\"]').textContent.includes('Mismatch')",
                timeout=20000)
            check("identical" in page.locator("[data-testid='verdict']").text_content(),
                  "browser engine verify identical")

            # 3. lint panel flags non-ascii
            page.wait_for_selector(".lint-panel", timeout=5000)
            check("non-ASCII" in page.locator(".lint-panel").inner_text(), "lint panel reports non-ASCII")

            # 4. preset applies parameters
            page.locator("#preset-select").select_option("heavy")
            check(page.locator("input[aria-label='Declarations value']").input_value() == "1500",
                  "heavy preset applies parameters")

            # 5. seed editing + hash routing
            page.locator("#seed-input").fill("7")
            page.wait_for_timeout(400)
            check(page.evaluate("location.hash.indexOf('#p=')") == 0, "hash encodes params")

            # 6. theme toggle
            before = page.evaluate("document.documentElement.classList.contains('dark')")
            page.get_by_title("Toggle theme").click()
            after = page.evaluate("document.documentElement.classList.contains('dark')")
            check(before != after, "theme toggles", f"before={before} after={after}")
            page.screenshot(path=os.path.join(shot_dir, "ui_desktop_light.png"))
            page.get_by_title("Toggle theme").click()

            # 7. server engine
            page.get_by_role("radio", name="server").click()
            page.wait_for_selector("#api-key-input", timeout=3000)
            check(True, "api key field appears for server engine")
            page.keyboard.press("Control+Enter")
            page.wait_for_function(
                "document.querySelector('[data-testid=\"verdict\"]').textContent.includes('complete') || "
                "document.querySelector('[data-testid=\"verdict\"]').textContent.includes('error')",
                timeout=30000)
            out2 = page.locator("[data-testid='output-editor'] textarea").input_value()
            check(len(out2) > len(PAYLOAD) * 5, "server engine produced output", f"len={len(out2)}")
            page.get_by_role("button", name="Verify equivalence in a sandbox").click()
            page.wait_for_function(
                "document.querySelector('[data-testid=\"verdict\"]').textContent.includes('identical') || "
                "document.querySelector('[data-testid=\"verdict\"]').textContent.includes('Mismatch')",
                timeout=20000)
            check("identical" in page.locator("[data-testid='verdict']").text_content(),
                  "server engine verify identical")

            # 8. file loading via picker input
            page.set_input_files("#file-picker", os.path.join(ROOT, "verifier", "v1", "payloads", "01_ascii_basic.js"))
            page.wait_for_timeout(300)
            check("fib" in page.locator("[data-testid='input-editor'] textarea").input_value(),
                  "file picker loads payload")
            page.get_by_role("button", name="Load sample").click()

            # 9. copy toast
            page.context.grant_permissions(["clipboard-read", "clipboard-write"])
            page.get_by_role("button", name="Copy output").click()
            page.wait_for_selector(".toast", timeout=3000)
            check("Copied" in page.locator(".toast").first.inner_text(), "copy shows toast")

            # 10. service worker
            regs = page.evaluate("navigator.serviceWorker.getRegistrations()")
            check(len(regs) >= 1, "service worker registered")

            # 11. mobile viewport: drawer opens, no horizontal scroll
            mob = browser.new_page(viewport={"width": 375, "height": 760})
            mob.goto(base, wait_until="domcontentloaded")
            mob.wait_for_selector("[data-testid='input-editor'] textarea", timeout=15000)
            mob.get_by_role("button", name="Open pipeline controls").click()
            mob.wait_for_selector(".sidebar-wrap.open", timeout=3000)
            check("Declarations" in mob.locator(".sidebar").inner_text(), "mobile drawer shows controls")
            hscroll = mob.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
            check(not hscroll, "no horizontal scroll at 375px")
            mob.screenshot(path=os.path.join(shot_dir, "ui_mobile.png"))

            # release gates
            real_errors = [e for e in console_errors if "favicon" not in e]
            check(len(real_errors) == 0, "zero console errors", "; ".join(real_errors[:3]))
            check(len(failed_requests) == 0, "zero failed requests", "; ".join(failed_requests[:3]))
            browser.close()
    finally:
        srv.shutdown()
        t.join(timeout=5)

    print(f"\nUI: {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
