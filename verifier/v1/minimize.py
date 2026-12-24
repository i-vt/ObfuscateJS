"""Delta-minimize a failing program. Usage:
   python3 verifier/v1/minimize.py --file fail.js --label py-pipeline
Labels: py-pipeline, rename-only, flatten-only, js-pipeline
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


def node_run(code, timeout=60):
    fd, path = tempfile.mkstemp(suffix=".js")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(code)
        r = subprocess.run(["node", path], capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout
    finally:
        os.unlink(path)


def transform(label, code, seed):
    if label == "rename-only":
        return RenameIdentifiers.rename_identifiers(code, rng=random.Random(seed))
    if label == "flatten-only":
        return FlattenControlFlow.flatten_control_flow(code, rng=random.Random(seed))
    if label == "py-pipeline":
        return obfuscate.run_pipeline(code, seed=seed, declaration_count=40,
                                      cave_count=4, string_ratio=0.8,
                                      comment_probability=0.3,
                                      deadcode_dir=os.path.join(ROOT, "deadcode"))
    if label == "js-pipeline":
        with tempfile.TemporaryDirectory() as td:
            i, o = os.path.join(td, "i.json"), os.path.join(td, "o.txt")
            with open(i, "w", encoding="utf-8") as f:
                json.dump({"code": code, "options": {
                    "seed": seed, "declarationCount": 40, "caveCount": 4,
                    "stringRatio": 0.8, "commentProbability": 0.3}}, f)
            r = subprocess.run(["node", JS_DRIVER, i, o], capture_output=True,
                               text=True, timeout=120)
            if r.returncode != 0:
                raise RuntimeError(r.stderr[:300])
            with open(o, encoding="utf-8") as f:
                return f.read()
    raise ValueError(label)


def broken(label, prog, seed):
    """True when the transform of `prog` does not execute identically to
    `prog` itself. Exceptions during transform count as broken."""
    base_rc, base_out = node_run(prog)
    if base_rc != 0:
        return False  # invalid programs are not pipeline bugs
    try:
        out = transform(label, prog, seed)
    except Exception:
        return True
    rc, stdout = node_run(out)
    return rc != base_rc or stdout != base_out


def minimize(label, prog, seed):
    assert broken(label, prog, seed), "not broken to start"
    lines = prog.split("\n")
    changed = True
    while changed:
        changed = False
        for i in range(len(lines)):
            cand = lines[:i] + lines[i + 1:]
            code = "\n".join(cand)
            if not code.strip():
                continue
            if broken(label, code, seed):
                lines = cand
                changed = True
                break
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--label", default="py-pipeline")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    prog = open(args.file, encoding="utf-8").read()
    small = minimize(args.label, prog, args.seed)
    print("=== minimized repro ===")
    print(small)
    print("=== transformed ===")
    print(transform(args.label, small, args.seed)[:1500])


if __name__ == "__main__":
    main()
