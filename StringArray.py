"""Stage: move string literals into a shuffled array behind a decoder.

Every eligible string literal in an expression position becomes
`_0xdec(0x1f)` and the strings live in a seeded-shuffled array at the top of
the payload. Only printable-ASCII strings in unambiguous positions (call
arguments, assignments, return values, case labels, array elements, operator
operands) are extracted; strings that could be property names are skipped.
"""
import argparse
import random
import re

from JsTokenizer import Unsupported, analyze, apply_rewrites

CONTENT_RE = re.compile(r'^["\']([\x20-\x21\x23-\x26\x28-\x5b\x5d-\x7e]{2,64})["\']$')

# Previous-token contexts where a string literal is unambiguously a value.
SAFE_PREV = {"(", "=", "return", "?", "[", "&&", "||", "??", "+", "!",
             "case", "typeof", "instanceof", "in", "of", "void", "delete",
             "=>", "==", "===", "!=", "!==", "<", ">", "<=", ">=", "&", "|",
             "^", "%", "*", "/", "-", "??=", "else", "do", "yield"}


def _generated_name(rng, taken, prefix):
    while True:
        name = prefix + format(rng.randint(0x1000, 0xFFFFF), "x")
        if name not in taken:
            taken.add(name)
            return name


def obfuscate_strings_to_array(js_code, rng=None):
    rng = rng or random
    try:
        tokens, _functions, _root, _refs = analyze(js_code)
    except Unsupported:
        return js_code

    taken = {t.text for t in tokens if t.kind in ("ident", "kw")}
    eligible = []
    for i, t in enumerate(tokens):
        if t.kind != "str":
            continue
        m = CONTENT_RE.match(t.text)
        if not m:
            continue
        j = i - 1
        while j >= 0 and tokens[j].kind in ("nl", "comment"):
            j -= 1
        prev = tokens[j] if j >= 0 else None
        if prev is None or (prev.kind in ("punct", "kw") and prev.text in SAFE_PREV):
            eligible.append((i, m.group(1)))

    if len(eligible) < 2:
        return js_code

    strings = []
    index = {}
    for _tok_i, content in eligible:
        if content not in index:
            index[content] = len(strings)
            strings.append(content)
    order = list(range(len(strings)))
    rng.shuffle(order)
    shuffled = [strings[k] for k in order]
    # usage must map an original index to its POSITION in the shuffled array
    position = [0] * len(strings)
    for pos, original in enumerate(order):
        position[original] = pos

    arr_name = _generated_name(rng, taken, "_0xs")
    dec_name = _generated_name(rng, taken, "_0xd")

    rewrites = []
    for tok_i, content in eligible:
        t = tokens[tok_i]
        rewrites.append((t.start, t.end, f"{dec_name}(0x{position[index[content]]:x})"))

    array_js = ", ".join(f'"{s}"' for s in shuffled)
    prelude = (f"var {arr_name} = [{array_js}];\n"
               f"var {dec_name} = function (i) {{ return {arr_name}[i]; }};\n")
    body = apply_rewrites(js_code, rewrites)
    return prelude + body


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Extract string literals into a shuffled decoder array."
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

    result = obfuscate_strings_to_array(code, rng=rng)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(result)
        print(f"Output written to {args.output}")
    else:
        print(result)


if __name__ == "__main__":
    main()
