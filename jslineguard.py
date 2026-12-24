"""Line-boundary safety scanner for JavaScript code.

The comment, declaration, and dead-code stages inject whole lines into code
they did not write. A new line must not land inside a multi-line template
literal, block comment, string, or template expression, and it must not slip
between two lines that JavaScript would parse as one statement.

safe_boundaries() returns the line indices where injection is provably safe.
Both the Python stages and the web UI port (pipeline.js) implement the same
scan so the two engines agree.
"""


def _scan(code):
    """Single pass over `code`.

    Returns (starts_clean, line_count) where starts_clean[k] is True when line
    k (0-based) begins in plain statement context: not inside a string,
    template literal (or its ${} expression), block comment, or regex.
    """
    NORMAL, SQ, DQ, TPL, BLOCK_COMMENT, REGEX, LINE_COMMENT = range(7)
    state = NORMAL
    stack = []  # brace depth of open ${...} template expressions
    starts_clean = [True]
    line_count = 1
    i, n = 0, len(code)
    last_sig = ""  # last significant char in NORMAL state (for regex vs /)
    depth = {"(": 0, "[": 0, "{": 0}
    pairs = {")": "(", "]": "[", "}": "{"}
    balanced = True

    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""

        if ch == "\n":
            line_count += 1
            if state == LINE_COMMENT:
                state = NORMAL  # line comments never span
            elif state == REGEX:
                state = NORMAL  # unterminated regex: original is invalid
            # SQ/DQ/TPL/BLOCK_COMMENT carry over; a string continues past the
            # newline only after a backslash, but flagging the next line dirty
            # in both cases is the conservative choice.
            starts_clean.append(state == NORMAL and not stack)
            i += 1
            continue

        if state == LINE_COMMENT:
            i += 1
            continue
        if state == BLOCK_COMMENT:
            if ch == "*" and nxt == "/":
                state = NORMAL
                i += 2
            else:
                i += 1
            continue
        if state in (SQ, DQ):
            quote = "'" if state == SQ else '"'
            if ch == "\\":
                i += 1 if nxt == "\n" else 2
                continue
            if ch == quote:
                state = NORMAL
                last_sig = ")"  # a closed string is a value
            i += 1
            continue
        if state == REGEX:
            if ch == "\\":
                i += 1 if nxt == "\n" else 2
                continue
            if ch == "[":
                # skip character class
                i += 1
                while i < n and code[i] != "]":
                    if code[i] == "\\":
                        i += 1
                    i += 1
                i += 1
                continue
            if ch == "/":
                state = NORMAL
                last_sig = ")"  # a regex is a value: next / is division
                i += 1
                while i < n and code[i].isalpha():
                    i += 1  # flags
                continue
            i += 1
            continue
        if state == TPL:
            if ch == "\\":
                i += 1 if nxt == "\n" else 2
                continue
            if ch == "`":
                state = NORMAL
                last_sig = ")"
                i += 1
                continue
            if ch == "$" and nxt == "{":
                stack.append(0)
                state = NORMAL
                last_sig = ""
                i += 2
                continue
            i += 1
            continue

        # NORMAL state
        if ch in " \t\r":
            i += 1
            continue
        if ch == "/" and nxt == "/":
            state = LINE_COMMENT
            i += 2
            continue
        if ch == "/" and nxt == "*":
            state = BLOCK_COMMENT
            i += 2
            continue
        if ch == "/":
            # A slash is division when a value precedes it, otherwise a regex.
            if not last_sig or last_sig.isalnum() or last_sig in "_$)]}":
                pass  # division (or nothing before it): keep scanning
            else:
                state = REGEX
                i += 1
                continue
        if ch == "'":
            state = SQ
        elif ch == '"':
            state = DQ
        elif ch == "`":
            state = TPL
        elif ch == "}" and stack:
            if stack[-1] == 0:
                stack.pop()
                state = TPL
            else:
                stack[-1] -= 1
        elif ch == "{" and stack:
            stack[-1] += 1
        elif ch in depth:
            depth[ch] += 1
        elif ch in pairs:
            depth[pairs[ch]] -= 1
            if depth[pairs[ch]] < 0:
                balanced = False
                depth[pairs[ch]] = 0
        last_sig = ch
        i += 1

    balanced = balanced and not stack and all(d == 0 for d in depth.values())
    return starts_clean, line_count, balanced


def braces_balanced(code):
    """Cheap string/comment-aware check that (){}[] are balanced in `code`.
    Used to reject deadcode corpus files that would not parse if injected."""
    return _scan(code)[2]


def _is_comment_only(line):
    s = line.strip()
    return not s or s.startswith("//")


def safe_boundaries(code):
    """Return sorted line indices k in [0..n] where a new line can be safely
    inserted before line k. k == len(lines) appends at the end of the file.

    A boundary is safe when the following line starts in plain context and the
    nearest non-comment code line above it ends a statement (;, { or }).
    """
    lines = code.split("\n")
    starts_clean, _, _ = _scan(code)
    safe = []
    for k in range(len(lines) + 1):
        if k < len(lines) and not starts_clean[k]:
            continue
        # walk up past blanks and // comments to find the previous code line
        j = k - 1
        while j >= 0 and _is_comment_only(lines[j]):
            j -= 1
        if j < 0:
            safe.append(k)  # nothing but comments/blanks above
            continue
        if lines[j].rstrip().endswith((";", "{", "}")):
            safe.append(k)
    return safe
