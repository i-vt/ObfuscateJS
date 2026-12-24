"""JavaScript tokenizer and scope analysis (dependency free).

Used by the rename, flatten, string-array, proxy, and lint stages. This is a
tokenizer, not a full parser: it tracks strings, templates (with ${} nesting),
comments, and regex literals, and builds a conservative scope tree from the
token stream. Constructs that cannot be analyzed safely raise Unsupported,
and callers must skip the file in that case.
"""
KEYWORDS = {
    "await", "break", "case", "catch", "continue", "debugger", "default",
    "delete", "do", "else", "finally", "for", "function", "if", "in",
    "instanceof", "new", "return", "switch", "this", "throw", "try",
    "typeof", "var", "void", "while", "let", "const", "null", "true",
    "false", "class", "extends", "super", "import", "export", "with",
    "yield", "static", "enum",
}
RESERVED = KEYWORDS | {"arguments", "eval", "implements", "interface",
                       "package", "private", "protected", "public"}

# Contextual keywords that are ordinary identifiers in most positions.
CONTEXTUAL = {"async", "get", "set", "of", "from", "as", "target"}


class Unsupported(Exception):
    """Raised when the code uses a construct the analyzer refuses to touch."""


class Token:
    __slots__ = ("kind", "text", "start", "end")

    def __init__(self, kind, text, start, end):
        self.kind = kind      # ident kw num str tpl regex punct comment nl
        self.text = text
        self.start = start    # offset in source
        self.end = end

    def __repr__(self):
        return f"Token({self.kind},{self.text!r})"


_MULTI_OPS = (">>>=", "===", "!==", ">>>", "<<=", ">>=", "**=", "...",
              "==", "!=", "<=", ">=", "&&", "||", "??", "?.", "++",
              "--", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=",
              "<<", ">>", "**", "=>")


def tokenize(code):
    """Split `code` into tokens. Raises Unsupported on unterminated input."""
    tokens = []
    NORMAL, SQ, DQ, TPL, BLOCK, REGEX, LINE = range(7)
    state = NORMAL
    tpl_stack = []  # brace depth of open ${...} expressions
    i, n = 0, len(code)
    last_sig = ""
    start = 0

    def push(kind, text, s, e):
        tokens.append(Token(kind, text, s, e))

    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""

        if ch in " \t\r":
            i += 1
            continue
        if ch == "\n":
            if state == LINE:
                state = NORMAL
            elif state == REGEX:
                state = NORMAL
            elif state in (SQ, DQ):
                raise Unsupported("unterminated string literal")
            elif state in (BLOCK, TPL):
                i += 1
                continue  # newline inside comment/template is not a token
            push("nl", "\n", i, i + 1)
            i += 1
            continue

        if state == LINE:
            i += 1
            continue
        if state == BLOCK:
            if ch == "*" and nxt == "/":
                state = NORMAL
                i += 2
            else:
                i += 1
            continue
        if state in (SQ, DQ):
            quote = "'" if state == SQ else '"'
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                state = NORMAL
                push("str", code[start:i + 1], start, i + 1)
                last_sig = ")"
                i += 1
                continue
            i += 1
            continue
        if state == REGEX:
            if ch == "\\":
                i += 2
                continue
            if ch == "[":
                i += 1
                while i < n and code[i] != "]":
                    if code[i] == "\\":
                        i += 1
                    i += 1
                i += 1
                continue
            if ch == "/":
                state = NORMAL
                i += 1
                while i < n and code[i].isalpha():
                    i += 1
                push("regex", code[start:i], start, i)
                last_sig = ")"
                continue
            i += 1
            continue
        if state == TPL:
            if ch == "\\":
                i += 2
                continue
            if ch == "`":
                state = NORMAL
                push("tpl", code[start:i + 1], start, i + 1)
                last_sig = ")"
                i += 1
                continue
            if ch == "$" and nxt == "{":
                tpl_stack.append(0)
                state = NORMAL
                last_sig = ""
                i += 2
                continue
            i += 1
            continue

        # NORMAL state
        start = i
        if ch == "/" and nxt == "/":
            state = LINE
            i += 2
            continue
        if ch == "/" and nxt == "*":
            state = BLOCK
            i += 2
            continue
        if ch == "/":
            if not last_sig or last_sig.isalnum() or last_sig in "_$)]}":
                pass  # division
            else:
                state = REGEX
                i += 1
                continue
        if ch == "'":
            state = SQ
            i += 1
            continue
        if ch == '"':
            state = DQ
            i += 1
            continue
        if ch == "`":
            state = TPL
            i += 1
            continue
        if ch == "}" and tpl_stack:
            if tpl_stack[-1] == 0:
                tpl_stack.pop()
                state = TPL
                i += 1
                continue
            tpl_stack[-1] -= 1
        if ch.isalpha() or ch in "_$":
            j = i + 1
            while j < n and (code[j].isalnum() or code[j] in "_$"):
                j += 1
            text = code[i:j]
            if text in KEYWORDS:
                kind = "kw"
            else:
                kind = "ident"
            push(kind, text, i, j)
            last_sig = text
            i = j
            continue
        if ch.isdigit() or (ch == "." and nxt.isdigit()):
            j = i + 1
            while j < n:
                c = code[j]
                if c.isalnum() or c == ".":
                    j += 1
                elif c in "+-" and j > i and code[j - 1] in "eE":
                    j += 1
                else:
                    break
            push("num", code[i:j], i, j)
            last_sig = "num"
            i = j
            continue
        for op in _MULTI_OPS:
            if code.startswith(op, i):
                push("punct", op, i, i + len(op))
                last_sig = op
                i += len(op)
                break
        else:
            push("punct", ch, i, i + 1)
            last_sig = ch
            i += 1

    if state in (SQ, DQ, REGEX, BLOCK):
        raise Unsupported("unterminated construct at end of input")
    return tokens


def apply_rewrites(code, rewrites):
    """Apply (start, end, replacement) spans to source text.

    `rewrites` use source offsets. Spans must not overlap; callers build them
    from token offsets so this always holds.
    """
    out = []
    last = 0
    for start, end, text in sorted(rewrites, key=lambda r: r[0]):
        out.append(code[last:start])
        out.append(text)
        last = end
    out.append(code[last:])
    return "".join(out)


def _matching(tokens, idx, open_t="(", close_t=")"):
    """Token index of the closer matching the opener at `idx`."""
    depth = 0
    for j in range(idx, len(tokens)):
        t = tokens[j]
        if t.kind != "punct":
            continue
        if t.text == open_t:
            depth += 1
        elif t.text == close_t:
            depth -= 1
            if depth == 0:
                return j
    raise Unsupported(f"unbalanced {open_t}")


def _matching_back(tokens, idx, open_t="(", close_t=")"):
    """Token index of the opener matching the closer at `idx` (scanning back)."""
    depth = 0
    for j in range(idx, -1, -1):
        t = tokens[j]
        if t.kind != "punct":
            continue
        if t.text == close_t:
            depth += 1
        elif t.text == open_t:
            depth -= 1
            if depth == 0:
                return j
    raise Unsupported(f"unbalanced {close_t}")


class Scope:
    __slots__ = ("kind", "parent", "decls", "children", "start_tok", "end_tok")

    def __init__(self, kind, parent, start_tok, end_tok):
        self.kind = kind          # 'global' | 'function' | 'block'
        self.parent = parent
        self.decls = {}           # name -> token index of the declaration
        self.children = []
        self.start_tok = start_tok
        self.end_tok = end_tok

    def lookup(self, name):
        s = self
        while s is not None:
            if name in s.decls:
                return s
            s = s.parent
        return None


class FunctionRec:
    __slots__ = ("kind", "name_idx", "param_tokens", "body_open", "body_close",
                 "scope", "start_tok")

    def __init__(self, kind, name_idx, param_tokens, body_open, body_close,
                 scope, start_tok):
        self.kind = kind            # 'function'
        self.name_idx = name_idx    # token index of the name or None
        self.param_tokens = param_tokens  # [(name, token_index)]
        self.body_open = body_open      # token index of '{'
        self.body_close = body_close    # token index of matching '}'
        self.scope = scope
        self.start_tok = start_tok


def _prev_sig(tokens, idx):
    j = idx - 1
    while j >= 0 and tokens[j].kind in ("nl", "comment"):
        j -= 1
    return j


def _param_names(tokens, open_idx, close_idx):
    """Extract (name, token_index) params from a parameter list token range.

    Only identifiers at the top level of the list are parameters; names
    inside default-value expressions (e.g. `function f(a, b = base)`) are
    references to outer scopes, not params.
    """
    params = []
    depth = 0
    k = open_idx + 1
    while k < close_idx:
        t = tokens[k]
        if t.kind == "punct":
            if t.text in "{[":
                raise Unsupported("destructuring parameter")
            if t.text in "([":
                depth += 1
            elif t.text in ")]":
                depth -= 1
            k += 1
            continue
        if t.kind == "ident" and t.text not in RESERVED and depth == 0:
            j = k - 1
            while j > open_idx and tokens[j].kind in ("nl", "comment"):
                j -= 1
            prev = tokens[j].text if j > open_idx else None
            # a param name directly follows '(' ',' or '...'; an ident after
            # '=' belongs to a default value expression
            if prev in (None, "(", ",", "..."):
                params.append((t.text, k))
        k += 1
    return params


def analyze(code):
    """Tokenize `code` and build the scope tree.

    Returns (tokens, functions, global_scope, refs) where refs maps every
    ident token index to the scope that lexically contains it. Raises
    Unsupported when the code uses constructs the analyzer refuses to model
    (class bodies, destructuring declarations, import/export, with, eval,
    generators, async code, super).
    """
    tokens = tokenize(code)
    for t in tokens:
        if t.kind == "kw" and t.text in ("import", "export", "with", "yield"):
            raise Unsupported(f"keyword '{t.text}' present")
        if t.kind == "kw" and t.text == "class":
            raise Unsupported("class present")
        if t.kind == "kw" and t.text == "super":
            raise Unsupported("super present")
        if t.kind == "ident" and t.text in ("eval", "async"):
            raise Unsupported(f"'{t.text}' present")

    root = Scope("global", None, 0, len(tokens))
    stack = [root]
    functions = []
    refs = {}
    pending_scopes = []   # block scopes to use for the next '{' (catch/arrow)
    i = 0
    n = len(tokens)

    def declare(scope, name, idx):
        if name not in scope.decls:
            scope.decls[name] = idx

    def scan_declaration(i, kw_scope, hoist):
        """Consume a var/let/const declaration starting at token i (the kw).
        Returns the index of the first token after the declaration."""
        decl_scope = kw_scope
        if hoist:
            while decl_scope.kind != "function" and decl_scope.parent is not None:
                decl_scope = decl_scope.parent
        j = i + 1
        expect_name = True
        paren = bracket = 0
        while j < n:
            tj = tokens[j]
            if tj.kind == "punct":
                if tj.text == "(":
                    paren += 1
                elif tj.text == ")":
                    paren -= 1
                    if paren < 0:
                        break
                elif tj.text == "[":
                    if bracket == 0 and paren == 0 and expect_name:
                        raise Unsupported("destructuring in declaration")
                    bracket += 1
                elif tj.text == "]":
                    bracket -= 1
                elif tj.text == "{":
                    if bracket == 0 and paren == 0 and expect_name:
                        raise Unsupported("destructuring in declaration")
                    bracket += 1
                elif tj.text == "}":
                    if bracket == 0:
                        break
                    bracket -= 1
                elif tj.text == ";" and paren == 0 and bracket == 0:
                    break
                elif tj.text == "," and paren == 0 and bracket == 0:
                    expect_name = True
                    j += 1
                    continue
            elif tj.kind == "kw":
                if tj.text in ("in", "of") and not expect_name and bracket == 0:
                    break
                if tj.text in ("if", "for", "while", "return", "switch", "do",
                               "throw", "else", "try", "function", "var",
                               "let", "const", "break", "continue") \
                        and paren == 0 and bracket == 0 and not expect_name:
                    break
            elif tj.kind == "ident" and expect_name and bracket == 0:
                declare(decl_scope, tj.text, j)
                expect_name = False
            j += 1
        return j

    while i < n:
        t = tokens[i]
        refs[i] = stack[-1]

        if t.kind == "punct":
            if t.text == "=>":
                # arrow function: params are the single ident or (list) before
                params = []
                p = _prev_sig(tokens, i)
                if p >= 0:
                    if tokens[p].text == ")":
                        o = _matching_back(tokens, p, "(", ")")
                        params = _param_names(tokens, o, p)
                    elif tokens[p].kind == "ident":
                        params = [(tokens[p].text, p)]
                arrow_scope = Scope("function", stack[-1], i, i)
                stack[-1].children.append(arrow_scope)
                for name, idx in params:
                    declare(arrow_scope, name, idx)
                    refs[idx] = arrow_scope  # param tokens live in the arrow scope
                # find the body
                j = i + 1
                while j < n and tokens[j].kind in ("nl", "comment"):
                    j += 1
                if j < n and tokens[j].text == "{":
                    pending_scopes.append(arrow_scope)
                    i = j + 1
                    continue
                # expression body: scope lasts until a boundary token
                stack.append(arrow_scope)
                depth = 0
                j = i + 1
                while j < n:
                    tj = tokens[j]
                    refs[j] = stack[-1]
                    if tj.kind == "punct":
                        if tj.text in "([{":
                            depth += 1
                        elif tj.text in ")]}":
                            if depth == 0:
                                break
                            depth -= 1
                        elif tj.text in (",", ";") and depth == 0:
                            break
                    elif tj.kind == "nl" and depth == 0:
                        break
                    j += 1
                stack.pop()
                i = j
                continue
            if t.text == "{":
                if pending_scopes:
                    stack.append(pending_scopes.pop())
                else:
                    stack.append(Scope("block", stack[-1], i, i))
                    stack[-2].children.append(stack[-1])
                i += 1
                continue
            if t.text == "}":
                if len(stack) > 1:
                    stack.pop()
                i += 1
                continue
            i += 1
            continue

        if t.kind == "ident":
            i += 1
            continue

        if t.kind == "kw":
            scope = stack[-1]
            if t.text == "function":
                j = i + 1
                name_idx = None
                if j < n and tokens[j].kind == "ident":
                    name_idx = j
                    j += 1
                while j < n and tokens[j].kind in ("nl", "comment"):
                    j += 1
                if j >= n or tokens[j].text != "(":
                    i += 1
                    continue
                close = _matching(tokens, j)
                params = _param_names(tokens, j, close)
                body_open = close + 1
                while body_open < n and tokens[body_open].kind in ("nl", "comment"):
                    body_open += 1
                if body_open >= n or tokens[body_open].text != "{":
                    i += 1
                    continue
                body_close = _matching(tokens, body_open, "{", "}")
                fn_scope = Scope("function", scope, body_open, body_close)
                scope.children.append(fn_scope)
                for name, idx in params:
                    declare(fn_scope, name, idx)
                    refs[idx] = fn_scope  # param tokens live in the fn scope
                if name_idx is not None:
                    declare(scope, tokens[name_idx].text, name_idx)
                functions.append(FunctionRec("function", name_idx, params,
                                             body_open, body_close, fn_scope, i))
                stack.append(fn_scope)
                i = body_open + 1
                continue
            if t.text == "var":
                i = scan_declaration(i, scope, hoist=True)
                continue
            if t.text in ("let", "const"):
                i = scan_declaration(i, scope, hoist=False)
                continue
            if t.text == "catch":
                j = _prev_sig(tokens, i)
                # handled generically; catch param attaches to the next block
                i += 1
                continue
            i += 1
            continue
        i += 1

    # consumers index refs by any token: fill gaps (jumped-over declaration
    # interiors) with the scope of the nearest preceding resolved token
    last = root
    filled = {}
    for k in range(n):
        if k in refs:
            last = refs[k]
        filled[k] = last
    return tokens, functions, root, filled
