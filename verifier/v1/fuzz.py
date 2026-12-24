"""Randomized equivalence fuzzing v1.

Generates random small JS programs (console.log output only, deterministic),
obfuscates each with a random seed through the default pipeline, and requires
byte-identical stdout under Node. Also exercises the browser JS port on a
subset. Run: python3 verifier/v1/fuzz.py [--count N]   (from project root)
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

import obfuscate  # noqa: E402

JS_DRIVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "js_driver.js")

UNICODE_POOL = ("héllo wörld 中文 ひらがな \U0001F600 \U0001F4A9 é è ê ñ ç ß ✓ "
                "مرحبا \u05e9\u05dc\u05d5\u05dd Ðj\u00e6vl\u00e5p")


def rand_string(rng):
    kind = rng.randint(0, 4)
    if kind == 0:
        return '"' + "".join(rng.choice("abcdefgh 12345") for _ in range(rng.randint(2, 20))) + '"'
    if kind == 1:
        return "'" + "".join(rng.choice("xyz XYZ !@#") for _ in range(rng.randint(2, 20))) + "'"
    if kind == 2:
        chars = rng.sample(UNICODE_POOL, rng.randint(2, 12))
        return '"' + "".join(chars) + '"'
    if kind == 3:
        inner = "".join(rng.choice("tpl {}$ abc") for _ in range(rng.randint(0, 8)))
        return "`pre " + inner + "`"
    word = "".join(rng.choice("qwrtypsdf") for _ in range(rng.randint(3, 10)))
    return '"\\x' + format(rng.randint(0x41, 0x7a), "02x") + " " + word + '"'


def rand_expr(rng, vars_):
    kind = rng.randint(0, 6)
    if kind == 0:
        return str(rng.randint(0, 10 ** rng.randint(1, 6)))
    if kind == 1:
        return rand_string(rng)
    if kind == 2 and vars_:
        return rng.choice(vars_)
    if kind == 3:
        return f"({rand_expr(rng, vars_)} + {rand_expr(rng, vars_)})"
    if kind == 4:
        return f"({rand_expr(rng, vars_)} * {rng.randint(2, 9)})"
    if kind == 5:
        return rng.choice(["true", "false", "null", "undefined"])
    return str(round(rng.uniform(0, 100), 3))


def gen_program(seed):
    rng = random.Random(seed)
    lines = []
    vars_ = []
    for i in range(rng.randint(3, 12)):
        action = rng.randint(0, 7)
        if action <= 1 and len(vars_) < 6:
            v = f"v{len(vars_)}"
            lines.append(f"var {v} = {rand_expr(rng, vars_)};")
            vars_.append(v)
        elif action == 2:
            lines.append(f"console.log({rand_expr(rng, vars_)});")
        elif action == 3 and vars_:
            v = rng.choice(vars_)
            lines.append(f"{v} = {rand_expr(rng, vars_)};")
        elif action == 4:
            lines.append(f"console.log([{rand_expr(rng, vars_)}, {rand_expr(rng, vars_)}].join('|'));")
        elif action in (5, 6) and len(lines) < 8:
            # a small function with params, locals, loops and a return
            p1, p2 = "pa", "pb"
            body = [f"var acc = {p1};",
                    f"for (var k = 0; k < 3; k++) acc = acc + {p2} + k;",
                    f"return acc;"]
            lines.append(f"function fn{i}({p1}, {p2}) {{\n    " +
                         "\n    ".join(body) + "\n}")
            lines.append(f"console.log('fn', fn{i}({rng.randint(0, 5)}, {rng.randint(1, 9)}));")
        else:
            lines.append(f"if ({rng.randint(0, 1)}) console.log('br', {rand_expr(rng, vars_)});")
    if rng.random() < 0.5:
        lines.insert(rng.randint(0, len(lines)),
                     "// comment with 'quotes' \"quotes\" `tick`")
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


def js_port_run(code, seed):
    with tempfile.TemporaryDirectory() as td:
        in_json, out_txt = os.path.join(td, "i.json"), os.path.join(td, "o.txt")
        with open(in_json, "w", encoding="utf-8") as f:
            json.dump({"code": code, "options": {
                "seed": seed, "declarationCount": 30, "caveCount": 3,
                "stringRatio": 0.8, "commentProbability": 0.3}}, f)
        r = subprocess.run(["node", JS_DRIVER, in_json, out_txt],
                           capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(r.stderr[:300])
        with open(out_txt, encoding="utf-8") as f:
            return f.read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=150)
    args = ap.parse_args()

    fails = 0
    for i in range(args.count):
        seed = random.Random(10_000 + i).randint(0, 2 ** 31)
        prog = gen_program(seed)
        rc_o, out_o, _ = node_run(prog)
        if rc_o != 0:
            print(f"skip {i}: generated program itself failed")
            continue
        obf = obfuscate.run_pipeline(prog, seed=seed,
                                     declaration_count=30, cave_count=3,
                                     string_ratio=0.8, comment_probability=0.3,
                                     deadcode_dir=os.path.join(ROOT, "deadcode"))
        rc_x, out_x, err_x = node_run(obf)
        ok = rc_x == rc_o and out_x == out_o
        if i % 5 == 0:
            obf_js = js_port_run(prog, seed)
            rc_j, out_j, err_j = node_run(obf_js)
            ok = ok and rc_j == rc_o and out_j == out_o
        if not ok:
            fails += 1
            print(f"FUZZ FAIL seed={seed}\n--- program ---\n{prog}\n"
                  f"rc orig={rc_o} py={rc_x} | match={out_x == out_o}\n"
                  f"obf stderr: {err_x[:300]}\norig out: {out_o[:200]!r}\n"
                  f"obf  out: {out_x[:200]!r}")
            if fails >= 5:
                break
    print(f"\nfuzz: {args.count} programs, {fails} failures")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
