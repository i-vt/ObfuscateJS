# Knowledge Transfer

Lessons learned while building and hardening ObfuscateJS. Each entry states
the symptom, the root cause, the fix, and a snippet for future reference.

## atob() is not UTF-8 safe

- **Symptom:** any payload with non-ASCII characters ran as mojibake
  (`héllo` came out as `hÃ©llo`), in both the Python pipeline and the
  browser port.
- **Cause:** `atob()` decodes base64 to a byte string where each byte
  becomes one Latin-1 character. Feeding that to `eval`/`Function`
  re-interprets the bytes as UTF-8 text, which corrupts multi-byte
  sequences.
- **Fix:** wrap with `decodeURIComponent(escape(atob(...)))`. `escape()`
  encodes the Latin-1 chars as `%XX`, and `decodeURIComponent()` reads the
  byte sequence as UTF-8. Added to `JsToBase64.py` and `AtobToChunks.py`
  and the `webui/pipeline.js` port.
- **Snippet:**

  ```js
  eval(decodeURIComponent(escape(atob(b64)));
  ```

## Line-based injection needs a safety scanner

- **Symptom:** the comment, declaration, and dead-code stages injected whole
  lines at random line numbers. On payloads with multi-line template
  literals, multi-line block comments, or line-continuation strings, the
  injected text landed inside the construct and changed program output or
  broke syntax.
- **Cause:** JavaScript is not line-oriented; only the tokenizer knows where
  a construct ends.
- **Fix:** `jslineguard.py` (mirrored as `scanLines`/`safeBoundaries` in
  `webui/pipeline.js`) scans the code once, tracking string, template,
  comment, and regex state, and returns line boundaries where a new line
  cannot change the program. The three stages only inject at those
  boundaries.
- **Trap found while writing it:** a naive escape skip (`i += 2` over `\`
  plus the next char) silently swallows the newline of a backslash line
  continuation, so line accounting drifts. The scanner must hand the newline
  to the line counter even when escaped.

  ```python
  if ch == "\\":
      i += 1 if nxt == "\n" else 2
      continue
  ```

## Regex vs division

- **Symptom:** a `/` after a value token (identifier, number, `)`, `]`,
  `}`) is division; anywhere else it starts a regex literal. Regex literals
  can contain quotes and brackets, which fools quote counting.
- **Cause:** without token context the scanner cannot tell the two apart.
- **Fix:** the scanner tracks the last significant token and only enters
  regex state when a value cannot precede the slash. When classification is
  wrong, the second line of defense is the boundary rule: a boundary is only
  safe when the previous code line ends a statement (`;`, `{`, `}`), which
  blocks ASI-sensitive injection between expression fragments.

  ```js
  var a = b
  [1, 2].forEach(f);   // one statement in JS - never inject between these
  ```

## Deadcode corpus validation

- **Symptom:** a `deadcode/` directory pointing at broken JS files produced
  obfuscated output that did not parse at all.
- **Cause:** cave are inserted verbatim; an unbalanced corpus file breaks
  the whole output.
- **Fix:** corpus files whose brackets are unbalanced (string/comment
  aware) are skipped; the stage falls back to built-in snippets. The same
  filter is applied to snippets served by `/api/corpus` before the browser
  pipeline uses them.

  ```python
  if braces_balanced(body):   # jslineguard.braces_balanced
      bodies.append(body)
  ```

## HTTP handlers must never drop connections

- **Symptom:** `GET /api/corpus?n=abc` or a stage list like `["varsplit"]`
  raised an uncaught exception, and the client saw the connection close with
  no HTTP response.
- **Cause:** no top-level exception handling in the request path, and no
  validation of query parameters or stage order before running the
  pipeline.
- **Fix:** parse `n` with a try/except returning 400, validate stage order
  before running (ValueError becomes a 400), and wrap both verb handlers in
  a catch-all that returns a JSON 500. An oversized request body is refused
  without reading it and the connection is closed, so unread bytes cannot
  poison the next keep-alive request.

  ```
  client: "Remote end closed connection"   # before
  client: 400 {"error": "'n' must be an integer"}   # after
  ```

## Parser-based stages (2.1)

- **Lesson:** a hand-rolled tokenizer plus scope tree powers rename,
  flatten, stringarray, proxy, opaque, and the linter. The core rule: when
  analysis is not 100% certain, raise `Unsupported` and leave the payload
  unchanged. A stage that does nothing is safe; a stage that guesses
  corrupts programs.
- **Error snippet:** the renamer once produced
  `function g(_0x2265c1f, _0x91b7684 = _0xd8f17ad)` with `var base = 5;`
  left in place, and Node reported `ReferenceError: _0xd8f17ad is not
  defined`. Default-value identifiers in parameter lists had been registered
  as parameters.
- **Fix:** parameter extraction now only takes top-level identifiers that
  follow `(`, `,`, or `...`.

  ```python
  if prev in (None, "(", ",", "..."):
      params.append((t.text, k))
  ```

- **Error snippet:** the flattener produced
  `case 1: let _0xcd614e3 = ...` and Node reported
  `ReferenceError: Cannot access '_0xcd614e3' before initialization`. A
  `let` moved into a switch-case clause changes its temporal dead zone.
- **Fix:** functions with direct `let`/`const` statements are skipped by the
  flattener.
- **Traps the tokenizer had to handle:**
  - Newlines inside block comments and template literals must not emit `nl`
    tokens, or every downstream consumer miscounts lines (the proxy stage
    once injected a declaration inside a block comment because of this).
  - `function` after `=`/`(`/`return` is a function expression, not a
    declaration. A statement splitter that treats every `function` keyword
    as a statement start cuts `var f = function () {};` in half.
  - A `:` after a name is a label or object key, except in ternaries
    (`c ? a : b`), where the middle operand is an ordinary reference. The
    renamer distinguishes by the preceding token.
  - Parameter tokens live in the function scope but the analyzer's walker
    jumps over the header: without explicit refs for param tokens, the
    signature keeps the old name while the body is renamed.
  - Shuffling an extracted string array needs the inverse permutation for
    usage indices; using the shuffle order directly returns wrong strings.
- **Debug info:** statement-level stages (opaque, flatten) must not both
  process nested function bodies. Keep only outermost ranges, otherwise
  rewrite spans overlap and offsets shift mid-application.

## Web UI remake (React)

- **Lesson:** the UI is a Vite + React + TS + Tailwind app in `webapp/`;
  `npm run build` emits static files copied into `webui/`. The Python
  server stays stdlib-only and serves the built assets; `pipeline.js`
  remains the verified engine, loaded as a global script before the bundle.
- **Gotchas:**
  - Serving hashed build assets needs no server change, but the content
    type for `.webmanifest` had to be added (`application/manifest+json`).
  - Grid layout trap: a single-row app grid without `grid-template-rows`
    sizes the row to content and the status bar overflows the viewport.
  - Playwright + service workers: `wait_until="networkidle"` hangs after
    SW registration; use `domcontentloaded`.
  - The same seed produces the same output from the Python and JavaScript
    pipeline ports only when both run on the server; the browser port uses
    a different PRNG (mulberry32 vs `random.Random`), so cross-engine
    equality is a semantic property, not byte equality.

## Fuzzing lessons

- **Lesson:** programs that print their own function sources
  (`console.log(fn)`, `fn.toString()`) cannot match after obfuscation; the
  printed text is the payload. This is inherent, not a bug. The hunt tools
  (`verifier/v1/hunt.py`) skip this class by checking for `function ` in the
  original stdout.
- **Debug info:** log-delta minimizers must re-baseline on every candidate.
  Comparing candidates against the original program's output reports false
  positives as soon as a removed line changes the program's own output.
- **Foreseeable issue:** the fuzz generators need a recursion budget in
  every recursive branch. One branch without a depth guard produced
  `RecursionError` inside `random.py` instead of a test failure.
