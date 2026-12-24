"""Stage: route whitelisted global objects through alias variables.

Every use of a known global (`console`, `Math`, `JSON`, ...) that is never
declared anywhere in the payload becomes an alias variable initialized after
the leading "use strict"-style directive prologue. The payload's external
touchpoints are no longer directly greppable, and the alias names are seeded.

Files that assign to one of these globals (mocking it) are left untouched,
because reads through an alias would bypass the mock.
"""
import argparse
import random

from JsTokenizer import Unsupported, analyze, apply_rewrites

GLOBALS = {
    "console", "window", "document", "globalThis", "self", "Math", "JSON",
    "Object", "Array", "String", "Number", "Boolean", "Symbol", "parseInt",
    "parseFloat", "isNaN", "isFinite", "Date", "RegExp", "Error", "TypeError",
    "RangeError", "Promise", "Map", "Set", "Reflect",
}


def _generated(rng, taken):
    while True:
        name = "_0g" + format(rng.randint(0x100, 0xFFFFFFF), "x")
        if name not in taken:
            taken.add(name)
            return name


def _prologue_end(tokens):
    """Token index after the leading directive-prologue (string statements)."""
    i = 0
    n = len(tokens)
    while i < n:
        j = i
        while j < n and tokens[j].kind in ("nl", "comment"):
            j += 1
        if j < n and tokens[j].kind == "str":
            k = j + 1
            while k < n and tokens[k].kind in ("nl", "comment"):
                k += 1
            if k < n and tokens[k].text == ";":
                i = k + 1
                continue
        break
    return i


def alias_globals(js_code, rng=None):
    rng = rng or random
    try:
        tokens, _functions, root, refs = analyze(js_code)
    except Unsupported:
        return js_code

    taken = {t.text for t in tokens if t.kind in ("ident", "kw")}

    uses = {}      # global name -> [token indexes of references]
    assigned = set()
    for i, t in enumerate(tokens):
        if t.kind != "ident" or t.text not in GLOBALS:
            continue
        if root.lookup(t.text) is not None:
            continue  # declared somewhere in the file: not a global use
        j = i + 1
        while j < len(tokens) and tokens[j].kind in ("nl", "comment"):
            j += 1
        if j < len(tokens) and tokens[j].text in ("=", "+=", "-=", "++", "--"):
            assigned.add(t.text)
            continue
        k = i - 1
        while k >= 0 and tokens[k].kind in ("nl", "comment"):
            k -= 1
        if k >= 0 and tokens[k].text == ".":
            continue  # property access, not the global itself
        uses.setdefault(t.text, []).append(i)

    uses = {name: idxs for name, idxs in uses.items() if name not in assigned}
    if not uses:
        return js_code

    aliases = {name: _generated(rng, taken) for name in uses}
    rewrites = []
    for name, idxs in uses.items():
        for i in idxs:
            t = tokens[i]
            rewrites.append((t.start, t.end, aliases[name]))

    decl = "var " + ", ".join(f"{aliases[n]} = {n}" for n in sorted(uses)) + ";"
    body = apply_rewrites(js_code, rewrites)

    # re-tokenize to insert after the directive prologue of the REWRITTEN body
    try:
        tokens2, _f, _r, _refs = analyze(body)
        insert_at = _prologue_end(tokens2)
        pos = tokens2[insert_at].start if insert_at < len(tokens2) else len(body)
        # skip leading blank lines so the decl lands on its own line cleanly
        return body[:pos] + "\n" + decl + "\n" + body[pos:]
    except Unsupported:
        return body[:0] + decl + "\n" + body  # fallback: very top


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Alias whitelisted globals behind seeded variables."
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

    result = alias_globals(code, rng=rng)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(result)
        print(f"Output written to {args.output}")
    else:
        print(result)


if __name__ == "__main__":
    main()
