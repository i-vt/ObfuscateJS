"""Stage: flatten function bodies into switch-dispatch loops.

Each eligible function body is rewritten into a state machine:

    function f(a) {
        var __st = 0, __dn = false, __rt;
        while (!__dn) {
            switch (__st) {
                case 0: <stmt0> __st = 1; break;
                case 1: <stmt1> __st = 2; break;
                default: __dn = true;
            }
        }
        return __rt;
    }

Direct `return` statements become assignments to the return slot plus a jump
to the default case. Statements stay in execution order, so semantics are
preserved. Functions that could break under this transform (try/catch, labels,
direct function declarations, generators, async, big bodies) are skipped.
"""
import argparse
import random

from JsTokenizer import (Unsupported, _matching, analyze, apply_rewrites)

MIN_STATEMENTS = 2
MAX_STATEMENTS = 40


def _skip_noise(tokens, i, end):
    while i < end and tokens[i].kind in ("nl", "comment"):
        i += 1
    return i


def split_statements(tokens, start, end):
    """Split a token range into direct-level statements.

    Returns a list of (start_tok, end_tok_exclusive). Raises Unsupported on
    statement shapes this splitter refuses to model.
    """
    stmts = []
    i = start
    while True:
        i = _skip_noise(tokens, i, end)
        if i >= end:
            break
        nxt = split_one(tokens, i, end)
        if nxt <= i:
            raise Unsupported("statement splitter made no progress")
        stmts.append((i, nxt))
        i = nxt
    return stmts


def split_one(tokens, i, end):
    t = tokens[i]
    if t.kind == "punct" and t.text == ";":
        return i + 1
    if t.kind == "punct" and t.text == "{":
        return _matching(tokens, i, "{", "}") + 1
    if t.kind == "kw":
        kw = t.text
        if kw == "function":
            j = i + 1
            if j < end and tokens[j].kind == "ident":
                j += 1
            j = _skip_noise(tokens, j, end)
            close = _matching(tokens, j)
            body = _skip_noise(tokens, close + 1, end)
            return _matching(tokens, body, "{", "}") + 1
        if kw in ("if", "for", "while", "switch", "catch"):
            j = _skip_noise(tokens, i + 1, end)
            if j < end and tokens[j].text == "(":
                j = _matching(tokens, j) + 1
            j = _skip_noise(tokens, j, end)
            j = split_one(tokens, j, end)          # the body
            j = _skip_noise(tokens, j, end)
            if kw == "if" and j < end and tokens[j].kind == "kw" \
                    and tokens[j].text == "else":
                j = _skip_noise(tokens, j + 1, end)
                j = split_one(tokens, j, end)      # the else body
            return j
        if kw == "try":
            j = _skip_noise(tokens, i + 1, end)
            j = split_one(tokens, j, end)          # try block
            while True:
                j = _skip_noise(tokens, j, end)
                if j < end and tokens[j].kind == "kw" and \
                        tokens[j].text in ("catch", "finally"):
                    j = _skip_noise(tokens, j + 1, end)
                    if j < end and tokens[j].text == "(":
                        j = _matching(tokens, j) + 1
                    j = _skip_noise(tokens, j, end)
                    j = split_one(tokens, j, end)
                else:
                    break
            return j
        if kw == "do":
            j = _skip_noise(tokens, i + 1, end)
            j = split_one(tokens, j, end)
            j = _skip_noise(tokens, j, end)
            if j < end and tokens[j].kind == "kw" and tokens[j].text == "while":
                j = _skip_noise(tokens, j + 1, end)
                if j < end and tokens[j].text == "(":
                    j = _matching(tokens, j) + 1
                j = _skip_noise(tokens, j, end)
                if j < end and tokens[j].text == ";":
                    j += 1
            return j
        if kw in ("var", "let", "const", "return", "throw", "debugger"):
            return _to_semicolon(tokens, i + 1, end)
        if kw in ("break", "continue"):
            j = _skip_noise(tokens, i + 1, end)
            if j < end and tokens[j].kind == "ident":
                j += 1
            j = _skip_noise(tokens, j, end)
            if j < end and tokens[j].text == ";":
                j += 1
            return j
        return _to_semicolon(tokens, i + 1, end)
    if t.kind == "ident":
        # possible label: ident ':' -> treat as one labeled statement
        j = _skip_noise(tokens, i + 1, end)
        if j < end and tokens[j].text == ":":
            j = _skip_noise(tokens, j + 1, end)
            return split_one(tokens, j, end)
    # expression statement: count from the first token itself, otherwise a
    # leading ( or [ makes the matching closer look unmatched and the
    # statement gets cut in half (e.g. IIFEs, array-led expressions)
    return _to_semicolon(tokens, i, end, had_start=True)


def _to_semicolon(tokens, i, end, had_start=False):
    paren = bracket = brace = 0
    while i < end:
        t = tokens[i]
        if t.kind == "punct":
            if t.text in "([{":
                if t.text == "(":
                    paren += 1
                elif t.text == "[":
                    bracket += 1
                else:
                    brace += 1
            elif t.text in ")]}":
                if t.text == ")":
                    paren -= 1
                elif t.text == "]":
                    bracket -= 1
                else:
                    brace -= 1
                if paren < 0 or bracket < 0 or brace < 0:
                    return i  # defensive: stop at unmatched closer
            elif t.text == ";" and paren == 0 and bracket == 0 and brace == 0:
                return i + 1
        elif t.kind == "kw" and paren == 0 and bracket == 0 and brace == 0:
            if t.text in ("if", "for", "while", "switch", "return", "var",
                          "let", "const", "do", "try"):
                return i  # next statement begins (missing semicolon case)
            if t.text == "function":
                # a function *declaration* starts a statement; a function
                # *expression* continues one (it follows =, (, return, ...)
                j = i - 1
                while j >= 0 and tokens[j].kind in ("nl", "comment"):
                    j -= 1
                prev = tokens[j].text if j >= 0 else None
                if prev is None or prev in (";", "{", "}"):
                    return i
        i += 1
    return i


def _flattenable(tokens, stmts):
    """Check the split statements for constructs that break flattening."""
    for start, end in stmts:
        t = tokens[start]
        if t.kind == "kw":
            if t.text in ("try",):
                return False
            if t.text == "function":
                return False   # direct function declaration: hoisting differs
            if t.text in ("let", "const"):
                # lexical declarations move into switch-case clauses, where
                # their TDZ/scoping changes (ReferenceError or wrong value)
                return False
        if t.kind == "ident":
            j = start + 1
            while j < end and tokens[j].kind in ("nl", "comment"):
                j += 1
            if j < end and tokens[j].text == ":":
                return False   # label
    return True


def _flatten_function(code, tokens, fn, taken, rng):
    body_open = fn.body_open
    body_close = fn.body_close
    stmts = split_statements(tokens, body_open + 1, body_close)
    if not (MIN_STATEMENTS <= len(stmts) <= MAX_STATEMENTS):
        return None
    if not _flattenable(tokens, stmts):
        return None

    def fresh(base):
        name = base
        while name in taken:
            name = base + format(rng.randint(0x10, 0xFFFF), "x")
        taken.add(name)
        return name

    st, dn, rt = fresh("__st"), fresh("__dn"), fresh("__rt")
    parts = []
    for k, (s, e) in enumerate(stmts):
        src = code[tokens[s].start:tokens[e - 1].end]
        head = src.lstrip()
        if head.startswith("return"):
            rest = head[len("return"):].strip()
            if rest.startswith(";"):
                inner = f"{st} = {len(stmts)}; break;"
            else:
                expr = rest
                if expr.endswith(";"):
                    expr = expr[:-1]
                inner = f"{rt} = {expr}; {st} = {len(stmts)}; break;"
        else:
            inner = f"{src}\n{st} = {k + 1}; break;"
        parts.append(f"            case {k}: {inner}")

    cases = "\n".join(parts)
    new_body = (
        f"{{\n    var {st} = 0, {dn} = false, {rt};\n"
        f"    while (!{dn}) {{\n"
        f"        switch ({st}) {{\n"
        f"{cases}\n"
        f"            default: {dn} = true;\n"
        f"        }}\n"
        f"    }}\n"
        f"    return {rt};\n"
        f"}}"
    )
    return (tokens[body_open].start, tokens[body_close].end, new_body)


def flatten_control_flow(js_code, rng=None):
    rng = rng or random
    try:
        tokens, functions, _root, _refs = analyze(js_code)
    except Unsupported:
        return js_code

    taken = {t.text for t in tokens if t.kind in ("ident", "kw")}
    rewrites = []
    for fn in functions:
        try:
            result = _flatten_function(js_code, tokens, fn, taken, rng)
        except Unsupported:
            result = None  # statement shape we refuse: skip this function
        if result is not None:
            rewrites.append(result)

    if not rewrites:
        return js_code

    # Nested functions both flattenable -> only keep the outermost, otherwise
    # inner rewrites would shift the outer function's stored offsets.
    kept = []
    for r in sorted(rewrites, key=lambda r: r[0]):
        if all(r[1] <= k[0] or r[0] >= k[1] for k in kept):
            kept.append(r)

    # apply from the end of the file backwards so offsets stay valid
    kept.sort(key=lambda r: r[0], reverse=True)
    return apply_rewrites(js_code, kept)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Flatten function bodies into switch dispatch loops."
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

    result = flatten_control_flow(code, rng=rng)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(result)
        print(f"Output written to {args.output}")
    else:
        print(result)


if __name__ == "__main__":
    main()
