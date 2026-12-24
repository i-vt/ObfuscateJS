# Knowledge Transfer

Lessons learned while hardening ObfuscateJS.

## atob() is not UTF-8 safe
- Symptom: any payload with non-ASCII characters ran as mojibake (`héllo` came
  out as `hÃ©llo`), in both the Python pipeline and the browser port.
- Cause: `atob()` decodes base64 to a byte string where each byte becomes one
  Latin-1 character. Feeding that to `eval`/`Function` re-interprets the bytes
  as if they were UTF-8 text, which corrupts multi-byte sequences.
- Fix: wrap with `decodeURIComponent(escape(atob(...)))`. `escape()` encodes
  the Latin-1 chars as `%XX`, and `decodeURIComponent()` reads the byte
  sequence as UTF-8. Added to `JsToBase64.py` and `AtobToChunks.py` (and the
  `webui/pipeline.js` port).

## Line-based injection needs a safety scanner
- Symptom: the comment, declaration, and dead-code stages injected whole lines
  at random line numbers. On payloads with multi-line template literals,
  multi-line block comments, or line-continuation strings, the injected text
  landed inside the construct and changed program output or broke syntax.
- Cause: JavaScript is not line-oriented; only the tokenizer knows where a
  construct ends.
- Fix: `jslineguard.py` (mirrored as `scanLines`/`safeBoundaries` in
  `webui/pipeline.js`) scans the code once, tracking string/template/comment/
  regex state, and returns line boundaries where a new line cannot change the
  program. The three stages only inject at those boundaries.
- Trap found while writing it: a naive escape skip (`i += 2` over `\` + next
  char) silently swallows the newline of a backslash line continuation, so
  line accounting drifts. The scanner must hand the newline to the line
  counter even when escaped.

## Regex vs division
- A `/` after a value token (identifier, number, `)`, `]`, `}`) is division;
  anywhere else it starts a regex literal. Regex literals can contain quotes
  and brackets, which fools quote counting. The scanner tracks the last
  significant token and only enters regex state when a value cannot precede
  the slash. When classification is wrong, the second line of defense is the
  boundary rule: a boundary is only safe when the previous code line ends a
  statement (`;`, `{`, `}`), which blocks ASI-sensitive injection between
  expression fragments.

## Deadcode corpus validation
- Symptom: a `deadcode/` directory pointing at broken JS files produced
  obfuscated output that did not parse at all.
- Fix: corpus files whose brackets are unbalanced (string/comment aware) are
  skipped; the stage falls back to built-in snippets. Same filter is applied
  to snippets served by `/api/corpus` before the browser pipeline uses them.

## HTTP handlers must never drop connections
- Symptom: `GET /api/corpus?n=abc` or a stage list like `["varsplit"]` raised
  an uncaught exception, and the client saw the connection close with no
  HTTP response.
- Fix: parse `n` with a try/except returning 400, validate stage order before
  running (ValueError becomes a 400), and wrap both verb handlers in a
  catch-all that returns a JSON 500.

## Parser-based stages (2.1)

- A hand-rolled tokenizer plus scope tree powers rename, flatten, stringarray,
  proxy, opaque, and the linter. The core rule: when analysis is not 100%
  certain, raise `Unsupported` and leave the payload unchanged. A stage that
  does nothing is safe; a stage that guesses corrupts programs.
- Classic traps the tokenizer had to handle:
  - Newlines inside block comments and template literals must NOT emit `nl`
    tokens, or every downstream consumer miscounts lines (the proxy stage
    once injected a declaration inside a block comment because of this).
  - `function` after `=`/`(`/`return` is a function expression, not a
    declaration. A statement splitter that treats every `function` keyword
    as a statement start cuts `var f = function () {};` in half and the
    pieces stop parsing.
  - A `:` after a name is a label or object key, EXCEPT in ternaries
    (`c ? a : b`), where the middle operand is an ordinary reference. The
    renamer distinguishes by the preceding token.
  - Parameter tokens live in the function scope but the analyzer's walker
    jumps over the header: without explicit refs for param tokens, the
    signature keeps the old name while the body is renamed.
  - Shuffling an extracted string array needs the INVERSE permutation for
    usage indices; using the shuffle order directly returns wrong strings.
- Statement-level stages (opaque, flatten) must not both process nested
  function bodies: keep only outermost ranges, otherwise rewrite spans
  overlap and offsets shift mid-application.

## Bug hunt findings (2026-12-24 session)

Real bugs found by adversarial fuzzing and fixed:
- Parameter default values (`function f(a, b = base)`) had their expression
  identifiers registered as parameters, so the renamer gave the outer
  variable and its default reference different names -> ReferenceError.
  Param extraction now only takes top-level idents that follow `(`, `,`, `...`.
- Flattening a function whose body had direct `let`/`const` declarations
  moved them into switch-case clauses, where their TDZ changes and V8 throws
  "Cannot access before initialization". Such functions are now skipped.
- The fuzz generators recursed without a depth cap in some `rexpr` branches
  (generator bug, not pipeline) and printed bare function references.
- Programs that print their own function sources (`console.log(fn)`,
  `fn.toString()`) cannot match after obfuscation - that is inherent, and is
  now documented as a known limitation and skipped by the hunt tools.
- Server: an oversized request body was rejected without reading it, which
  desyncs HTTP keep-alive; the connection now closes. The rate-limiter
  bucket table grew without bound; stale clients are swept every 5 minutes.
- Web UI had no way to send the API key, making the server engine unusable
  when OBF_API_KEY is set; there is an api key field now (sessionStorage).

Tooling added: `verifier/v1/hunt.py` (adversarial generator + differential
checks + full repro dumps), `verifier/v1/minimize.py` (delta minimizer).

## Web UI remake (React)
- The UI is a Vite + React + TS + Tailwind app in `webapp/`; `npm run build`
  emits static files copied into `webui/`. The Python server stays
  stdlib-only and serves the built assets; `pipeline.js` remains the verified
  engine, loaded as a global script before the bundle.
- Serving hashed build assets needs no server change, but the content type
  for `.webmanifest` had to be added (application/manifest+json).
- Grid layout trap: a single-row app grid without `grid-template-rows`
  sizes the row to content and the status bar overflows the viewport.
- Playwright + service workers: `wait_until="networkidle"` hangs after SW
  registration; use `domcontentloaded`.
