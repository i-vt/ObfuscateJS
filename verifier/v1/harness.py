"""Robustness harness v1.

Checks (see CRITERIA.md):
  A. Default-pipeline equivalence, Python port and JS port, seeds {0,1,42},
     over every payload in payloads/.
  B. Line-based stages (comments/declarations/deadcode) applied directly to
     raw payloads - output must execute identically.
  C. Stage-order / unknown-stage handling - clean errors only, no tracebacks.
  D. pytest regression suite still passes.

Usage: python3 verifier/v1/harness.py [--full]   (run from the project root)
Exit code 0 = all checks pass.
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import obfuscate  # noqa: E402
import AddRandomComments  # noqa: E402
import AddRandomDeclarations  # noqa: E402
import AddDeadCode  # noqa: E402

PAYLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "payloads")
JS_DRIVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "js_driver.js")
SEEDS = [0, 1, 42]
# Small counts keep the matrix fast; a full-scale run is a separate check.
OPTS = dict(declaration_count=60, cave_count=6, string_ratio=0.8,
            comment_probability=0.25, deadcode_dir=os.path.join(ROOT, "deadcode"))

failures = []
passes = 0


def log(ok, label, detail=""):
    global passes
    if ok:
        passes += 1
    else:
        failures.append((label, detail))
        print(f"FAIL {label}\n     {detail[:600]}")


def node_run(code, timeout=60):
    """Execute JS with node; returns (rc, stdout, stderr)."""
    fd, path = tempfile.mkstemp(suffix=".js")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(code)
        r = subprocess.run(["node", path], capture_output=True, text=True,
                           timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    finally:
        os.unlink(path)


def node_check(code):
    fd, path = tempfile.mkstemp(suffix=".js")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(code)
        r = subprocess.run(["node", "--check", path], capture_output=True,
                           text=True, timeout=60)
        return r.returncode == 0, r.stderr
    finally:
        os.unlink(path)


def js_port_run(code, seed):
    """Run the browser pipeline port under node; returns obfuscated output."""
    with tempfile.TemporaryDirectory() as td:
        in_json = os.path.join(td, "in.json")
        out_txt = os.path.join(td, "out.txt")
        with open(in_json, "w", encoding="utf-8") as f:
            json.dump({"code": code, "options": {
                "seed": seed,
                "declarationCount": OPTS["declaration_count"],
                "caveCount": OPTS["cave_count"],
                "stringRatio": OPTS["string_ratio"],
                "commentProbability": OPTS["comment_probability"],
            }}, f)
        r = subprocess.run(["node", JS_DRIVER, in_json, out_txt],
                           capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"js driver failed: {r.stderr[:400]}")
        with open(out_txt, encoding="utf-8") as f:
            return f.read()


def check_equivalence(tag, payload, obfuscated):
    """Execute original and obfuscated; compare stdout + exit code."""
    rc_o, out_o, err_o = node_run(payload)
    rc_x, out_x, err_x = node_run(obfuscated)
    ok_rc = rc_x == rc_o
    ok_out = out_x == out_o
    ok_syn, syn_err = node_check(obfuscated)
    log(ok_rc and ok_out and ok_syn and rc_o == 0,
        tag,
        f"rc orig={rc_o} obf={rc_x} | stdout match={ok_out} | syntax={ok_syn}\n"
        f"  orig stdout: {out_o[:200]!r}\n  obf stdout:  {out_x[:200]!r}\n"
        f"  syntax err: {syn_err[:200]} obf stderr: {err_x[:200]}")


def check_a_full_scale():
    """One full-default-scale run (1500 declarations, 420 caves)."""
    payload = open(os.path.join(PAYLOAD_DIR, "06_template_literals.js"),
                   encoding="utf-8").read()
    out = obfuscate.run_pipeline(payload, seed=7, verbose=False)
    rc_o, out_o, _ = node_run(payload)
    rc_x, out_x, err_x = node_run(out, timeout=180)
    log(rc_x == rc_o == 0 and out_x == out_o,
        "A.full-scale default pipeline",
        f"rc={rc_x}/{rc_o} match={out_x == out_o} err={err_x[:200]}")


def main():
    full = "--full" in sys.argv
    payloads = sorted(f for f in os.listdir(PAYLOAD_DIR) if f.endswith(".js"))

    for name in payloads:
        with open(os.path.join(PAYLOAD_DIR, name), encoding="utf-8") as f:
            payload = f.read()
        for seed in SEEDS:
            # Python port, default pipeline
            try:
                obf = obfuscate.run_pipeline(payload, seed=seed, **OPTS)
                check_equivalence(f"A.py {name} seed={seed}", payload, obf)
            except Exception as exc:
                log(False, f"A.py {name} seed={seed}", f"pipeline raised: {exc!r}")
            # JS port, default pipeline
            try:
                obf_js = js_port_run(payload, seed)
                check_equivalence(f"A.js {name} seed={seed}", payload, obf_js)
            except Exception as exc:
                log(False, f"A.js {name} seed={seed}", f"js port raised: {exc!r}")

    # B. line-based stages directly on raw payloads
    raw_targets = ["06_template_literals.js", "07_template_in_fn.js",
                   "10_line_comments.js", "11_block_comments.js",
                   "12_string_continuation.js", "08_regex_literals.js"]
    for name in raw_targets:
        with open(os.path.join(PAYLOAD_DIR, name), encoding="utf-8") as f:
            payload = f.read()
        variants = {
            "comments": AddRandomComments.add_random_comments_to_js(
                payload, probability=0.5, rng=__import__("random").Random(3)),
            "declarations": AddRandomDeclarations.inject_random_vars(
                payload, count=40, rng=__import__("random").Random(3)),
            "deadcode": AddDeadCode.inject_code_caves(
                payload, num_caves=8, rng=__import__("random").Random(3),
                js_files=[]),
        }
        for stage, code in variants.items():
            check_equivalence(f"B.{stage} raw {name}", payload, code)

    # C. stage-order safety
    cases = [
        (["varsplit"], "varsplit without chunks"),
        (["chunks", "varsplit"], "chunks then varsplit"),
        (["bogus"], "unknown stage"),
        (["base64", "varsplit"], "base64 then varsplit (no chunks)"),
    ]
    for stages, label in cases:
        try:
            obfuscate.run_pipeline("console.log(1);", stages=stages, seed=1, **OPTS)
            log(label == "chunks then varsplit",
                f"C.order {label}", "expected a clean error, got none")
        except ValueError as exc:
            log("Traceback" not in str(exc) and "chunks" in str(exc).lower()
                or label == "chunks then varsplit",
                f"C.order {label}", f"ValueError: {exc}")
        except Exception as exc:
            log(False, f"C.order {label}", f"unexpected {type(exc).__name__}: {exc}")

    # CLI: bad --skip must error cleanly (no traceback in stderr)
    for skip_args, label in [(["--skip", "chunks"], "skip chunks"),
                             (["--skip", "bogus"], "skip bogus")]:
        r = subprocess.run(
            [sys.executable, os.path.join(ROOT, "obfuscate.py"),
             "--file", os.path.join(PAYLOAD_DIR, "01_ascii_basic.js"),
             "--quiet"] + skip_args,
            capture_output=True, text=True, timeout=120)
        clean = r.returncode != 0 and "Traceback" not in r.stderr
        log(clean, f"C.cli {label}",
            f"rc={r.returncode} stderr={r.stderr[-300:]!r}")

    # D. existing pytest suite
    r = subprocess.run([sys.executable, "-m", "pytest", "tests/", "-q"],
                       cwd=ROOT, capture_output=True, text=True, timeout=600)
    log(r.returncode == 0, "D.pytest regression",
        f"rc={r.returncode} tail={r.stdout[-300:]!r}{r.stderr[-200:]!r}")

    if full:
        check_a_full_scale()

    print(f"\n{'='*60}\nPASSED {passes} checks, {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
