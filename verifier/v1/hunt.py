"""Bug hunt: adversarial randomized testing of the full pipeline.

Generates nasty programs (nested closures, defaults, labels, ASI hazards,
unicode, templates, regexes, getters...), then requires:
  - the default Python pipeline output executes identically
  - the default JS-port output executes identically
  - rename-only and flatten-only outputs execute identically
  - a fixed seed is deterministic

Usage: python3 verifier/v1/hunt.py [--count N] [--seed S]
"""
import argparse
import json
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import FlattenControlFlow  # noqa: E402
import RenameIdentifiers  # noqa: E402
import obfuscate  # noqa: E402

JS_DRIVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "js_driver.js")

UNICODE = list("héllo wörld 中文 ひらがな \U0001F600 \U0001F4A9 é ñ ✓ مرحبا \u05e9\u05dc\u05d5\u05dd \U0001F389")
WORDS = ["alpha", "beta", "gamma", "delta", "item", "value", "temp", "acc", "res", "cur", "idx", "name", "label"]


def rs(rng, n=None):
    n = n or rng.randint(2, 10)
    return "".join(rng.choice("abcdefghjklmnpqrstuvwxyz_") for _ in range(n))


def rstring(rng):
    kind = rng.randint(0, 5)
    if kind == 0:
        body = "".join(rng.choice("abc xyz 123") for _ in range(rng.randint(2, 15)))
        return '"%s"' % body
    if kind == 1:
        body = "".join(rng.choice("qwe rty 456 !@#") for _ in range(rng.randint(2, 15)))
        return "'%s'" % body
    if kind == 2:
        return '"%s"' % "".join(rng.choice(UNICODE) for _ in range(rng.randint(2, 8)))
    if kind == 3:
        inner = "".join(rng.choice("tpl $ {} abc 42") for _ in range(rng.randint(0, 10)))
        return "`pre %s post`" % inner
    if kind == 4:
        return '"esc \\"q\\" \\n \\t end"'
    return '"\\x41 hex %s"' % rs(rng, 3)


def rexpr(rng, vars_, depth=0):
    if depth >= 3:
        # leaf only: no deeper recursion
        k = rng.randint(0, 2)
        if k == 0:
            return str(rng.randint(0, 500))
        if k == 1:
            return rstring(rng)
        return rng.choice(vars_) if vars_ else str(rng.randint(0, 9))
    k = rng.randint(0, 8)
    if k == 0:
        return str(rng.randint(0, 500))
    if k == 1:
        return rstring(rng)
    if k == 2 and vars_:
        return rng.choice(vars_)
    if k == 3 and depth < 2:
        return "(%s %s %s)" % (rexpr(rng, vars_, depth + 1),
                               rng.choice(["+", "*", "-", "%"]), rexpr(rng, vars_, depth + 1))
    if k == 4 and depth < 2:
        return "(%s ? %s : %s)" % (rexpr(rng, vars_, depth + 1),
                                   rexpr(rng, vars_, depth + 1), rexpr(rng, vars_, depth + 1))
    if k == 5:
        return rng.choice(["true", "false", "null"])
    if k == 6:
        return "Math.max(%s, %s)" % (rng.randint(0, 9), rng.randint(0, 9))
    if k == 7:
        return "JSON.stringify(%s)" % rexpr(rng, vars_, depth + 1)
    return "[%s, %s].join('|')" % (rexpr(rng, vars_, depth + 1), rexpr(rng, vars_, depth + 1))


def rstmt(rng, vars_, indent, depth):
    pad = "  " * indent
    k = rng.randint(0, 11)
    if k <= 2 and len(vars_) < 8:
        v = rs(rng, rng.randint(2, 8))
        decl = rng.choice(["var", "var", "let", "const"])
        vars_.append(v)
        return f"{pad}{decl} {v} = {rexpr(rng, vars_)};"
    if k == 3:
        return f"{pad}console.log({rexpr(rng, vars_)});"
    if k == 4 and vars_:
        return f"{pad}{rng.choice(vars_)} = {rexpr(rng, vars_)};"
    if k == 5 and depth < 2:
        body_vars = list(vars_)
        body = rblock(rng, body_vars, indent + 1, depth + 1, rng.randint(1, 3))
        if rng.random() < 0.3:
            return (f"{pad}for (var {rs(rng, 2)} = 0; {rs(rng, 2)} < {rng.randint(2, 4)}; {rs(rng, 2)}++) {{\n{body}\n{pad}}}")
        return f"{pad}if ({rexpr(rng, vars_)}) {{\n{body}\n{pad}}}"
    if k == 6 and depth < 2:
        p1, p2 = rs(rng, 3), rs(rng, 3)
        inner_vars = [p1, p2]
        inner = rblock(rng, inner_vars, indent + 2, depth + 1, rng.randint(1, 3))
        default = f" = {rexpr(rng, vars_)}" if rng.random() < 0.35 else ""
        fn = rs(rng, rng.randint(3, 8))
        # NOTE: function names are deliberately kept out of the printable
        # variable pool: printing a function reference prints its source,
        # which obfuscation legitimately changes (known limitation).
        ret = f"  {' ' * indent}return {rexpr(rng, inner_vars)};"
        return (f"{pad}function {fn}({p1}, {p2}{default}) {{\n{inner}\n{ret}\n{pad}}}\n"
                f"{pad}console.log({fn}({rng.randint(0, 5)}, {rexpr(rng, vars_)}));")
    if k == 7 and depth < 2:
        body = rblock(rng, list(vars_), indent + 1, depth + 1, rng.randint(1, 2))
        return f"{pad}try {{\n{body}\n{pad}}} catch (e) {{\n{pad}  console.log('caught');\n{pad}}}"
    if k == 8 and depth < 2:
        cases = "".join(
            f"{pad}  case {i}: console.log('c{i}', {rexpr(rng, vars_)}); break;\n"
            for i in range(rng.randint(1, 3)))
        return f"{pad}switch ({rng.randint(0, 3)}) {{\n{cases}{pad}  default: console.log('d');\n{pad}}}"
    if k == 9:
        return f"{pad}console.log({rstring(rng)}.length);"
    if k == 10:
        return f"{pad}console.log(/[a-z]+{rng.randint(0, 9)}/.test('{rs(rng, 4)}'));"
    if k == 11 and depth == 0:
        fn = rs(rng, 5)
        body = rblock(rng, list(vars_), indent + 1, depth + 1, 2)
        return f"{pad}function {fn}() {{\n{body}\n{pad}}}\n{pad}console.log({fn}());"
    return f"{pad}console.log({rexpr(rng, vars_)});"


def rblock(rng, vars_, indent, depth, n):
    return "\n".join(rstmt(rng, vars_, indent, depth) for _ in range(n))


def gen_program(rng):
    lines = []
    # occasional directive prologue
    if rng.random() < 0.15:
        lines.append('"use strict";')
    vars_ = []
    n = rng.randint(4, 14)
    for _ in range(n):
        lines.append(rstmt(rng, vars_, 0, 0))
    # occasional ASI hazard: var without semicolon then bracket-led line
    if rng.random() < 0.2:
        v = rs(rng, 3)
        lines.append(f"var {v} = {rng.randint(1, 9)}")
        lines.append(f";[{rng.randint(1, 5)}, {rng.randint(1, 5)}].forEach(function (q) {{ console.log(q + {v}); }});")
    # occasional comment with quotes
    if rng.random() < 0.3:
        lines.insert(rng.randint(0, len(lines)),
                     "// comment with 'single' \"double\" `tick` /slashes/")
    return "\n".join(lines) + "\n"


def node_run(code, timeout=60):
    fd, path = tempfile.mkstemp(suffix=".js")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(code)
        r = subprocess.run(["node", path], capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    finally:
        os.unlink(path)


def js_port(code, seed):
    with tempfile.TemporaryDirectory() as td:
        i, o = os.path.join(td, "i.json"), os.path.join(td, "o.txt")
        with open(i, "w", encoding="utf-8") as f:
            json.dump({"code": code, "options": {
                "seed": seed, "declarationCount": 40, "caveCount": 4,
                "stringRatio": 0.8, "commentProbability": 0.3}}, f)
        r = subprocess.run(["node", JS_DRIVER, i, o], capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(r.stderr[:300])
        with open(o, encoding="utf-8") as f:
            return f.read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=300)
    ap.add_argument("--seed", type=int, default=999)
    ap.add_argument("--max-report", type=int, default=6)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    fails = []
    checked = 0
    for i in range(args.count):
        prog = gen_program(rng)
        rc_o, out_o, err_o = node_run(prog)
        if rc_o != 0:
            continue  # generator produced invalid JS; not a pipeline bug
        checked += 1
        if "function " in out_o:
            # program prints its own function source: obfuscation changes
            # that text by design, output cannot match (known limitation)
            continue
        seed = rng.randint(0, 2**31)
        checks = []
        try:
            py = obfuscate.run_pipeline(prog, seed=seed, declaration_count=40,
                                        cave_count=4, string_ratio=0.8,
                                        comment_probability=0.3,
                                        deadcode_dir=os.path.join(ROOT, "deadcode"))
            checks.append(("py-pipeline", py))
            checks.append(("rename-only", RenameIdentifiers.rename_identifiers(
                prog, rng=random.Random(seed))))
            checks.append(("flatten-only", FlattenControlFlow.flatten_control_flow(
                prog, rng=random.Random(seed))))
            checks.append(("js-pipeline", js_port(prog, seed)))
        except Exception as exc:
            fails.append(("RAISED", prog, repr(exc)[:300]))
            continue
        # determinism
        try:
            again = obfuscate.run_pipeline(prog, seed=seed, declaration_count=40,
                                           cave_count=4, string_ratio=0.8,
                                           comment_probability=0.3,
                                           deadcode_dir=os.path.join(ROOT, "deadcode"))
            if again != py:
                fails.append(("NONDETERMINISM", prog, "same seed produced different output"))
        except Exception as exc:
            fails.append(("RAISED-2", prog, repr(exc)[:200]))

        for label, code in checks:
            rc, out, err = node_run(code)
            if rc != rc_o or out != out_o:
                fails.append((label, prog,
                              f"seed={seed} rc={rc}/{rc_o} match={out == out_o} "
                              f"err={err[:180]!r}"))
                break

        if len(fails) >= args.max_report:
            break

    print(f"hunt: {checked} valid programs checked, {len(fails)} bugs")
    os.makedirs(os.path.join(ROOT, "verifier", "runs", "hunt_repros"),
                exist_ok=True)
    for n, (label, prog, detail) in enumerate(fails):
        print(f"\n### BUG [{label}] {detail}")
        safe = "".join(c if c.isalnum() else "_" for c in detail[:40])
        repro_path = os.path.join(
            ROOT, "verifier", "runs", "hunt_repros",
            f"{n:02d}_{label}_{safe}.js")
        with open(repro_path, "w", encoding="utf-8") as f:
            f.write(prog)
        print(f"(full repro: {repro_path})")
        print(prog[:800])
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
