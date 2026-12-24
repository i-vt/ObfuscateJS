"""Stage: wrap random statements in always-true opaque predicates.

Expression statements and assignments at function-body or top level are
wrapped as `if (<always-true condition>) { ... }`. Execution is unchanged
(the conditions are provably true in browsers and Node), but the statement
boundaries stop matching the visual structure. let/const declarations and
control-flow statements are never wrapped because block scoping or dangling
else could change semantics.
"""
import argparse
import random

from JsTokenizer import Unsupported, analyze
from FlattenControlFlow import split_statements

WRAP_PROBABILITY = 0.35
MAX_STMT_CHARS = 400


def true_conditions(rng):
    return [
        "!![]",
        "typeof [] === 'object'",
        "1 !== 0",
        "[].length === 0",
        "(function () { return 1; })()",
        "Math.max(1, 2) > 1",
        "parseInt('10', 10) === 10",
        "null == undefined",
        "'b' > 'a'",
        "({}).constructor === Object",
        "[0].concat(1).length > 1",
        "typeof 'x' === typeof 'y'",
        "isNaN(+'not-a-number')",
        f"{rng.randint(2, 9)} > {rng.randint(0, 1)}",
        "('' + 0.5).indexOf('.') !== -1",
    ]


def _wrap_statement(code, tokens, start, end, rng):
    src = code[tokens[start].start:tokens[end - 1].end]
    if len(src) > MAX_STMT_CHARS:
        return None
    head = src.lstrip()
    if head.startswith(("let ", "const ", "var ", "function", "return",
                        "throw", "if", "for", "while", "do", "switch",
                        "try", "break", "continue", "debugger", "{")):
        return None
    if head.startswith("//") or head.startswith("/*"):
        return None
    # a label looks like `ident :` at statement start
    j = start + 1
    while j < end and tokens[j].kind in ("nl", "comment"):
        j += 1
    if tokens[start].kind == "ident" and j < end and tokens[j].text == ":":
        return None
    cond = rng.choice(true_conditions(rng))
    return (tokens[start].start, tokens[end - 1].end,
            f"if ({cond}) {{\n{src}\n}}")


def wrap_opaque(js_code, probability=WRAP_PROBABILITY, rng=None):
    rng = rng or random
    try:
        tokens, functions, _root, _refs = analyze(js_code)
    except Unsupported:
        return js_code

    # Wrap top-level statements only. Function bodies are covered by the
    # flatten stage, and mixing body ranges with top-level ranges overlaps
    # for function expressions assigned to variables.
    outermost = []
    try:
        for s, e in split_statements(tokens, 0, len(tokens)):
            outermost.append((s, e))
    except Unsupported:
        pass

    rewrites = []
    for start, end in outermost:
        try:
            stmts = split_statements(tokens, start, end)
        except Unsupported:
            continue
        for s, e in stmts:
            if rng.random() >= probability:
                continue
            r = _wrap_statement(js_code, tokens, s, e, rng)
            if r is not None:
                rewrites.append(r)

    if not rewrites:
        return js_code
    rewrites.sort(key=lambda r: r[0], reverse=True)
    from JsTokenizer import apply_rewrites
    return apply_rewrites(js_code, rewrites)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Wrap statements in always-true opaque predicates."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--file', '-f', type=str, help="JavaScript file to process.")
    group.add_argument('--code', '-c', type=str, help="Raw JavaScript code to process.")
    parser.add_argument('--output', '-o', type=str, help="Output file (optional).")
    parser.add_argument('--probability', '-p', type=float, default=WRAP_PROBABILITY,
                        help="Per-statement wrap probability (default 0.35).")
    parser.add_argument('--seed', type=int, default=None, help="Random seed.")
    args = parser.parse_args(argv)
    rng = random.Random(args.seed)

    if args.file:
        with open(args.file, 'r', encoding='utf-8') as f:
            code = f.read()
    else:
        code = args.code

    result = wrap_opaque(code, probability=args.probability, rng=rng)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(result)
        print(f"Output written to {args.output}")
    else:
        print(result)


if __name__ == "__main__":
    main()
