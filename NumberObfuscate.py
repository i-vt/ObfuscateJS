"""Stage: rewrite integer literals as equivalent seeded expressions.

`42` becomes e.g. `(0x2a ^ 0)`, `(17 + 25)`, or `parseInt("2a", 16)`. Only
plain decimal integers in expression positions are rewritten; object keys and
array positions after commas are left alone because a parenthesized
expression is not valid as a property name there.
"""
import argparse
import random
import re

from JsTokenizer import Unsupported, analyze, apply_rewrites

PLAIN_INT = re.compile(r"^[0-9]+$")
MIN_VALUE, MAX_VALUE = 2, 99999


def _forms(value, rng):
    forms = [
        f"0x{value:x}",
        f"({value + 1} - 1)",
        f'parseInt("{value:x}", 16)',
        f"({value ^ 0x5a5a} ^ 0x5a5a)",
    ]
    a = rng.randint(2, 9)
    b, c = divmod(value, a)
    if c == 0:
        forms.append(f"({a} * {b})")
    forms.append(f"({b} * {a} + {c})")
    d = rng.randint(1, min(50, value))
    forms.append(f"({value - d} + {d})")
    return forms


def obfuscate_numbers(js_code, rng=None):
    rng = rng or random
    try:
        tokens, _functions, _root, _refs = analyze(js_code)
    except Unsupported:
        return js_code

    rewrites = []
    i = 0
    n = len(tokens)
    while i < n:
        t = tokens[i]
        if t.kind == "num" and PLAIN_INT.match(t.text):
            prev = None
            j = i - 1
            while j >= 0 and tokens[j].kind in ("nl", "comment"):
                j -= 1
            if j >= 0:
                prev = tokens[j]
            safe_prev = prev is None or prev.text not in ("{", ",", ".")
            in_range = MIN_VALUE <= int(t.text) <= MAX_VALUE
            if safe_prev and in_range:
                forms = _forms(int(t.text), rng)
                rewrites.append((t.start, t.end, rng.choice(forms)))
        i += 1

    if not rewrites:
        return js_code
    return apply_rewrites(js_code, rewrites)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Rewrite integer literals as equivalent seeded expressions."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--file', '-f', type=str, help="JavaScript file to process.")
    group.add_argument('--code', '-c', type=str, help="Raw JavaScript code to process.")
    parser.add_argument('--output', '-o', type=str, help="Output file (optional).")
    parser.add_argument('--seed', type=int, default=None, help="Random seed.")
    args = parser.parse_args(argv)
    rng = random.Random(args.seed)

    if args.file:
        with open(args.file, 'r', encoding='utf-8') as f:
            code = f.read()
    else:
        code = args.code

    result = obfuscate_numbers(code, rng=rng)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(result)
        print(f"Output written to {args.output}")
    else:
        print(result)


if __name__ == "__main__":
    main()
