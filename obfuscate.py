"""Unified pipeline runner: run the whole obfuscation chain in one command.

Stages (in default order):
    base64        JsToBase64        - eval(atob("...")) wrapper
    chunks        AtobToChunks      - re-encode and split into chunk array IIFE
    varsplit      AtobChunkVariableSplitter - one variable per chunk
    strings       StringEscaper     - hex/unicode-escape string literals
    comments      AddRandomComments - random gibberish comments
    declarations  AddRandomDeclarations   - random unused variables
    deadcode      AddDeadCode       - never-executing code caves

Example:
    python3 obfuscate.py --file payload.js -o obfuscated.js --seed 42 \\
        --declarations 1500 --caves 420
"""
import argparse
import random
import sys

import AddDeadCode
import AddRandomComments
import AddRandomDeclarations
import AtobChunkVariableSplitter
import AtobToChunks
import JsToBase64
import StringEscaper
from entropy import shannon_entropy

STAGES = ["base64", "chunks", "varsplit", "strings", "comments", "declarations", "deadcode"]


def run_pipeline(js_code, stages=None, seed=None, declaration_count=1500,
                 cave_count=420, string_ratio=0.8, comment_probability=0.15,
                 deadcode_dir="./deadcode", verbose=False):
    """Run the selected obfuscation stages over `js_code` and return the result.

    A fixed `seed` makes the entire pipeline deterministic.
    """
    stages = stages or STAGES
    rng = random.Random(seed)
    unknown = [s for s in stages if s not in STAGES]
    if unknown:
        raise ValueError(f"Unknown stage(s): {', '.join(unknown)} (choose from {', '.join(STAGES)})")

    js_files = AddDeadCode.get_all_js_files(deadcode_dir) if "deadcode" in stages else None

    for stage in stages:
        before = len(js_code.encode("utf-8"))
        if stage == "base64":
            js_code = JsToBase64.js_to_base64_wrapper(js_code)
        elif stage == "chunks":
            b64 = JsToBase64.js_to_base64(js_code)
            js_code = AtobToChunks.obfuscate_encoded_js(b64, rng=rng)
        elif stage == "varsplit":
            js_code = AtobChunkVariableSplitter.process_js(js_code, rng=rng)
        elif stage == "strings":
            js_code = StringEscaper.obfuscate_strings(js_code, ratio=string_ratio, rng=rng)
        elif stage == "comments":
            js_code = AddRandomComments.add_random_comments_to_js(
                js_code, probability=comment_probability, rng=rng)
        elif stage == "declarations":
            js_code = AddRandomDeclarations.inject_random_vars(
                js_code, count=declaration_count, rng=rng)
        elif stage == "deadcode":
            js_code = AddDeadCode.inject_code_caves(
                js_code, num_caves=cave_count, rng=rng, js_files=js_files)
        if verbose:
            after = len(js_code.encode("utf-8"))
            print(f"[{stage:<12}] {before:>9,} -> {after:>9,} bytes "
                  f"(entropy {shannon_entropy(js_code.encode('utf-8')):.3f} bits/byte)",
                  file=sys.stderr)

    return js_code


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run the full ObfuscateJS pipeline in a single command.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Stages, in default order: " + ", ".join(STAGES),
    )
    parser.add_argument('--file', '-f', type=str, required=True, help="JavaScript file to obfuscate.")
    parser.add_argument('--output', '-o', type=str, help="Output file (default: stdout).")
    parser.add_argument('--seed', type=int, default=None, help="Random seed for reproducible output.")
    parser.add_argument('--skip', nargs='+', default=[], metavar='STAGE',
                        help="Stages to skip (e.g. --skip strings comments).")
    parser.add_argument('--declarations', '-n', type=int, default=1500,
                        help="Random declarations to inject (default: 1500).")
    parser.add_argument('--caves', type=int, default=420,
                        help="Dead-code caves to inject (default: 420).")
    parser.add_argument('--string-ratio', type=float, default=0.8,
                        help="Fraction of strings to escape (default: 0.8).")
    parser.add_argument('--comment-probability', type=float, default=0.15,
                        help="Per-line comment probability (default: 0.15).")
    parser.add_argument('--deadcode-dir', type=str, default='./deadcode',
                        help="Directory with .js files for code caves (default: ./deadcode).")
    parser.add_argument('--quiet', '-q', action='store_true', help="Suppress per-stage stats.")

    args = parser.parse_args(argv)

    with open(args.file, 'r', encoding='utf-8') as f:
        js_code = f.read()

    stages = [s for s in STAGES if s not in args.skip]
    result = run_pipeline(
        js_code, stages=stages, seed=args.seed,
        declaration_count=args.declarations, cave_count=args.caves,
        string_ratio=args.string_ratio, comment_probability=args.comment_probability,
        deadcode_dir=args.deadcode_dir, verbose=not args.quiet,
    )

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(result)
        print(f"[+] Obfuscated output written to {args.output}", file=sys.stderr)
    else:
        print(result)


if __name__ == '__main__':
    main()
