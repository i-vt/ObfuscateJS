"""Stage: rename local identifiers to seeded opaque names.

Scope-aware renaming driven by the tokenizer's scope tree: only identifiers
declared in a function or block scope are renamed, and every occurrence that
resolves to that declaration is rewritten consistently. Property accesses
(after a dot), property keys and labels (before a colon), and any name that
appears as a string literal anywhere in the file (possible computed access)
are never renamed. Files using constructs the analyzer cannot model
(classes, destructuring, eval, with, async, generators, import/export) are
returned unchanged.
"""
import argparse
import random
import re

from JsTokenizer import RESERVED, Unsupported, analyze, apply_rewrites

HEX_NAME = re.compile(r"^[_$][\w$]*$")


def _generated(rng, taken):
    while True:
        name = "_0x" + format(rng.randint(0x100, 0xFFFFFFF), "x")
        if name not in taken and name not in RESERVED:
            taken.add(name)
            return name


def rename_identifiers(js_code, rng=None):
    rng = rng or random
    try:
        tokens, _functions, root, refs = analyze(js_code)
    except Unsupported:
        return js_code

    taken = {t.text for t in tokens if t.kind in ("ident", "kw")}

    # names that appear as string literals: possible computed access -> skip
    string_names = set()
    for t in tokens:
        if t.kind == "str" and len(t.text) >= 4:
            inner = t.text[1:-1]
            if re.fullmatch(r"[A-Za-z_$][\w$]*", inner):
                string_names.add(inner)

    # collect declarations: (scope, name) -> decl token index
    decls = []
    stack = [root]
    visited = set()

    def walk(scope):
        if id(scope) in visited:
            return
        visited.add(id(scope))
        for name, idx in scope.decls.items():
            decls.append((scope, name, idx))
        for child in scope.children:
            walk(child)

    walk(root)

    renames = {}   # (scope_id, name) -> new name
    for scope, name, _idx in decls:
        if scope.kind == "global" or name in string_names:
            continue
        renames[(id(scope), name)] = _generated(rng, taken)

    if not renames:
        return js_code

    rewrites = []
    for i, t in enumerate(tokens):
        if t.kind != "ident":
            continue
        # resolve through ancestors: inner scopes may reference outer decls
        scope = refs[i]
        new_name = None
        while scope is not None:
            if t.text in scope.decls:
                new_name = renames.get((id(scope), t.text))
                break
            scope = scope.parent
        if new_name is None:
            continue
        # skip property accesses and property keys / labels
        j = i - 1
        while j >= 0 and tokens[j].kind in ("nl", "comment"):
            j -= 1
        if j >= 0 and tokens[j].text == ".":
            continue
        j = i + 1
        while j < len(tokens) and tokens[j].kind in ("nl", "comment"):
            j += 1
        if j < len(tokens) and tokens[j].text == ":":
            # ':' after a name: object key or label, but a ternary middle
            # operand also sits before ':' - distinguish by what precedes
            k = i - 1
            while k >= 0 and tokens[k].kind in ("nl", "comment"):
                k -= 1
            prev_text = tokens[k].text if k >= 0 else None
            if prev_text in ("{", ",", ";", "}") or prev_text is None:
                continue  # property key / label, not a reference
        rewrites.append((t.start, t.end, new_name))

    if not rewrites:
        return js_code
    return apply_rewrites(js_code, rewrites)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Rename local identifiers to opaque seeded names."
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

    result = rename_identifiers(code, rng=rng)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(result)
        print(f"Output written to {args.output}")
    else:
        print(result)


if __name__ == "__main__":
    main()
