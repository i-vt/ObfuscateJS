/*
 * pipeline.js - Browser/Node port of the ObfuscateJS pipeline.
 *
 * Mirrors the Python stages (JsToBase64, AtobToChunks, AtobChunkVariableSplitter,
 * StringEscaper, AddRandomComments, AddRandomDeclarations, AddDeadCode) so the
 * web UI can run fully client-side. Works in the browser (window.ObfuscateJS)
 * and in Node (module.exports) so the pytest suite can drive it via `node`.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.ObfuscateJS = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  /* ------------------------------------------------------------------ *
   * Seeded PRNG (mulberry32) - makes the whole pipeline deterministic  *
   * ------------------------------------------------------------------ */
  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a |= 0;
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  class Rng {
    constructor(seed) {
      this._next = mulberry32(seed == null ? (Math.random() * 2 ** 32) >>> 0 : seed);
    }
    random() {
      return this._next();
    }
    randint(min, max) {
      // inclusive on both ends, like Python's random.randint
      return min + Math.floor(this._next() * (max - min + 1));
    }
    choice(arr) {
      return arr[Math.floor(this._next() * arr.length)];
    }
    choices(arr, k) {
      const out = [];
      for (let i = 0; i < k; i++) out.push(this.choice(arr));
      return out;
    }
  }

  /* ------------------------------------------------------------------ *
   * Base64 helpers (UTF-8 safe, browser + Node)                        *
   * ------------------------------------------------------------------ */
  function b64encode(str) {
    if (typeof Buffer !== "undefined") return Buffer.from(str, "utf-8").toString("base64");
    const bytes = new TextEncoder().encode(str);
    let bin = "";
    const CHUNK = 0x8000;
    for (let i = 0; i < bytes.length; i += CHUNK) {
      bin += String.fromCharCode.apply(null, bytes.subarray(i, i + CHUNK));
    }
    return btoa(bin);
  }

  /* ------------------------------------------------------------------ *
   * Stage 1: base64 wrapper                                            *
   * ------------------------------------------------------------------ */
  function jsToBase64(code) {
    return b64encode(code);
  }

  function jsToBase64Wrapper(code) {
    // escape() + decodeURIComponent() undo atob()'s Latin-1 interpretation so
    // non-ASCII payload characters survive the round trip.
    return `eval(decodeURIComponent(escape(atob("${jsToBase64(code)}"))));`;
  }

  /* ------------------------------------------------------------------ *
   * Stage 2: chunking                                                  *
   * ------------------------------------------------------------------ */
  function randomVar(length, rng) {
    const letters = "abcdefghijklmnopqrstuvwxyz";
    let out = "";
    for (let i = 0; i < length; i++) out += letters[rng.randint(0, 25)];
    return out;
  }

  function splitBase64(s, minChunk, maxChunk, rng) {
    minChunk = minChunk == null ? 3 : minChunk;
    maxChunk = maxChunk == null ? 10 : maxChunk;
    const chunks = [];
    let i = 0;
    while (i < s.length) {
      const remaining = s.length - i;
      if (remaining <= maxChunk) {
        chunks.push(s.slice(i));
        break;
      }
      const maxValid = Math.min(maxChunk, remaining - minChunk);
      const size = rng.randint(minChunk, maxValid);
      chunks.push(s.slice(i, i + size));
      i += size;
    }
    return chunks;
  }

  function obfuscateEncodedJs(b64, rng) {
    const chunks = splitBase64(b64, 3, 10, rng);
    const used = new Set();
    const fresh = () => {
      let name = randomVar(6, rng);
      while (used.has(name)) name = randomVar(6, rng);
      used.add(name);
      return name;
    };
    const arrVar = fresh();
    const joinerVar = fresh();
    const atobVar = fresh();
    const unescVar = fresh();
    const escVar = fresh();
    const funcVar = fresh();
    const arrayJs = "[" + chunks.map((c) => `"${c}"`).join(",") + "]";
    return (
      "(function() {\n" +
      `    var ${arrVar} = ${arrayJs};\n` +
      `    var ${joinerVar} = ${arrVar}.join("");\n` +
      `    var ${atobVar} = this["\\x61\\x74\\x6f\\x62"];\n` +
      `    var ${unescVar} = this["\\x64\\x65\\x63\\x6f\\x64\\x65\\x55\\x52\\x49\\x43\\x6f\\x6d\\x70\\x6f\\x6e\\x65\\x6e\\x74"];\n` +
      `    var ${escVar} = this["\\x65\\x73\\x63\\x61\\x70\\x65"];\n` +
      `    var ${funcVar} = Function;\n` +
      `    ${funcVar}(${unescVar}(${escVar}(${atobVar}(${joinerVar}))))();\n` +
      "})();"
    );
  }

  /* ------------------------------------------------------------------ *
   * Stage 3: chunk variable splitter                                   *
   * ------------------------------------------------------------------ */
  const ARRAY_DECL_RE = /var\s+([A-Za-z_$][\w$]*)\s*=\s*(\[(?:\s*"[^"\n]*"\s*,?)+\])\s*;/;

  function extractArray(js) {
    const m = js.match(ARRAY_DECL_RE);
    if (!m) {
      throw new Error(
        "No chunk array declaration found - is this the output of the chunks stage?"
      );
    }
    const items = JSON.parse(m[2]);
    return { varName: m[1], items, index: m.index, length: m[0].length };
  }

  function generateRandomNames(size, rng, length) {
    length = length == null ? 15 : length;
    const names = new Set();
    while (names.size < size) {
      names.add(randomVar(rng.randint(5, length), rng));
    }
    return Array.from(names).sort();
  }

  function splitChunkVariables(js, rng) {
    const { varName, items, index, length } = extractArray(js);
    const names = generateRandomNames(items.length, rng);
    const lines = items.map((item, i) => `    var ${names[i]} = '${item}';`);
    lines.push(`    var ${varName} = [` + names.join(", ") + "];");
    const replacement = "\n" + lines.join("\n") + "\n    ";
    return js.slice(0, index) + replacement + js.slice(index + length);
  }

  /* ------------------------------------------------------------------ *
   * Stage 4: string escaper                                            *
   * ------------------------------------------------------------------ */
  // Printable ASCII only (space..~ minus quotes/backslash). A \x escape reads
  // exactly two hex digits in JS, so chars above U+00FF must never be escaped.
  const STRING_RE = /(["'])([\x20-\x21\x23-\x26\x28-\x5b\x5d-\x7e]{2,120})\1/g;

  function escapeChar(ch, rng) {
    const code = ch.charCodeAt(0);
    if (rng.random() < 0.5) return "\\x" + code.toString(16).padStart(2, "0");
    return "\\u" + code.toString(16).padStart(4, "0");
  }

  function escapeStringContent(content, rng, escapeRatio) {
    escapeRatio = escapeRatio == null ? 0.85 : escapeRatio;
    let out = "";
    for (const ch of content) {
      out += rng.random() < escapeRatio ? escapeChar(ch, rng) : ch;
    }
    return out;
  }

  function escapeStrings(js, ratio, rng) {
    ratio = ratio == null ? 0.8 : ratio;
    ratio = Math.max(0, Math.min(1, ratio));
    return js.replace(STRING_RE, (whole, quote, content) => {
      if (rng.random() < ratio) return quote + escapeStringContent(content, rng) + quote;
      return whole;
    });
  }

  /* ------------------------------------------------------------------ *
   * Line-boundary safety scanner (mirror of jslineguard.py)            *
   * ------------------------------------------------------------------ */
  function scanLines(code) {
    var NORMAL = 0, SQ = 1, DQ = 2, TPL = 3, BLOCK = 4, REGEX = 5, LINEC = 6;
    var state = NORMAL;
    var stack = [];
    var startsClean = [true];
    var i = 0, n = code.length;
    var lastSig = "";
    var depth = { "(": 0, "[": 0, "{": 0 };
    var pairs = { ")": "(", "]": "[", "}": "{" };
    var balanced = true;
    function isAlnum(c) { return /[0-9A-Za-z]/.test(c); }

    while (i < n) {
      var ch = code[i];
      var nxt = i + 1 < n ? code[i + 1] : "";
      if (ch === "\n") {
        if (state === LINEC) state = NORMAL;
        else if (state === REGEX) state = NORMAL;
        startsClean.push(state === NORMAL && stack.length === 0);
        i += 1;
        continue;
      }
      if (state === LINEC) { i += 1; continue; }
      if (state === BLOCK) {
        if (ch === "*" && nxt === "/") { state = NORMAL; i += 2; } else i += 1;
        continue;
      }
      if (state === SQ || state === DQ) {
        var quote = state === SQ ? "'" : '"';
        if (ch === "\\") { i += nxt === "\n" ? 1 : 2; continue; }
        if (ch === quote) { state = NORMAL; lastSig = ")"; }
        i += 1;
        continue;
      }
      if (state === REGEX) {
        if (ch === "\\") { i += nxt === "\n" ? 1 : 2; continue; }
        if (ch === "[") {
          i += 1;
          while (i < n && code[i] !== "]") { if (code[i] === "\\") i += 1; i += 1; }
          i += 1;
          continue;
        }
        if (ch === "/") {
          state = NORMAL;
          lastSig = ")";
          i += 1;
          while (i < n && /[a-z]/i.test(code[i])) i += 1;
          continue;
        }
        i += 1;
        continue;
      }
      if (state === TPL) {
        if (ch === "\\") { i += nxt === "\n" ? 1 : 2; continue; }
        if (ch === "`") { state = NORMAL; lastSig = ")"; i += 1; continue; }
        if (ch === "$" && nxt === "{") { stack.push(0); state = NORMAL; lastSig = ""; i += 2; continue; }
        i += 1;
        continue;
      }
      // NORMAL
      if (ch === " " || ch === "\t" || ch === "\r") { i += 1; continue; }
      if (ch === "/" && nxt === "/") { state = LINEC; i += 2; continue; }
      if (ch === "/" && nxt === "*") { state = BLOCK; i += 2; continue; }
      if (ch === "/") {
        if (!lastSig || isAlnum(lastSig) || "_$)]}".indexOf(lastSig) !== -1) {
          // division: keep scanning
        } else {
          state = REGEX;
          i += 1;
          continue;
        }
      }
      if (ch === "'") state = SQ;
      else if (ch === '"') state = DQ;
      else if (ch === "`") state = TPL;
      else if (ch === "}" && stack.length) {
        if (stack[stack.length - 1] === 0) { stack.pop(); state = TPL; }
        else stack[stack.length - 1] -= 1;
      } else if (ch === "{" && stack.length) {
        stack[stack.length - 1] += 1;
      } else if (ch === "(" || ch === "[" || ch === "{") {
        depth[ch] += 1;
      } else if (ch === ")" || ch === "]" || ch === "}") {
        depth[pairs[ch]] -= 1;
        if (depth[pairs[ch]] < 0) { balanced = false; depth[pairs[ch]] = 0; }
      }
      lastSig = ch;
      i += 1;
    }
    balanced = balanced && stack.length === 0 &&
      depth["("] === 0 && depth["["] === 0 && depth["{"] === 0;
    return { startsClean: startsClean, balanced: balanced };
  }

  function isCommentOnly(line) {
    var s = line.trim();
    return !s || s.indexOf("//") === 0;
  }

  function safeBoundaries(code) {
    var lines = code.split("\n");
    var scanned = scanLines(code);
    var safe = [];
    for (var k = 0; k <= lines.length; k++) {
      if (k < lines.length && !scanned.startsClean[k]) continue;
      var j = k - 1;
      while (j >= 0 && isCommentOnly(lines[j])) j -= 1;
      if (j < 0) { safe.push(k); continue; }
      var t = lines[j].replace(/\s+$/, "");
      if (t.charAt(t.length - 1) === ";" || t.charAt(t.length - 1) === "{" ||
          t.charAt(t.length - 1) === "}") safe.push(k);
    }
    return safe;
  }

  function bracesBalanced(code) {
    return scanLines(code).balanced;
  }

  /* ------------------------------------------------------------------ *
   * Stage 5: random comments                                           *
   * ------------------------------------------------------------------ */
  const DICTIONARY_WORDS = [
    "hello", "world", "function", "variable", "object", "string", "number",
    "array", "loop", "code", "compile", "script", "value", "return", "define",
    "constant", "export", "import", "debug", "async", "await", "event",
  ];
  const FUNCTION_PATTERN = /^\s*(function\s+\w+|\w+\s*=\s*function|\w+\s*:\s*function|\w+\s*\(.*\)\s*{)/;

  function randomWords(rng, n, dictRatio) {
    n = n == null ? 15 : n;
    dictRatio = dictRatio == null ? 0.9 : dictRatio;
    const count = rng.randint(1, n);
    const words = [];
    for (let i = 0; i < count; i++) {
      if (rng.random() < dictRatio) words.push(rng.choice(DICTIONARY_WORDS));
      else words.push(randomVar(rng.randint(4, 8), rng));
    }
    return words.join(" ");
  }

  function addRandomComments(js, probability, rng) {
    probability = probability == null ? 0.15 : probability;
    const lines = js.split("\n");
    const boundaries = new Set(safeBoundaries(js));
    const out = [];
    for (let k = 0; k < lines.length; k++) {
      if (boundaries.has(k) &&
          (FUNCTION_PATTERN.test(lines[k]) || rng.random() < probability)) {
        out.push("// " + randomWords(rng));
      }
      out.push(lines[k]);
    }
    return out.join("\n");
  }

  /* ------------------------------------------------------------------ *
   * Stage 6: random declarations                                       *
   * ------------------------------------------------------------------ */
  function injectRandomDeclarations(js, count, rng) {
    count = count == null ? 5 : count;
    if (count <= 0) return js;
    const lines = js.split("\n");
    const boundaries = safeBoundaries(js);
    if (!boundaries.length) return js;
    const positions = rng.choices(boundaries, count).sort((a, b) => a - b);
    const used = new Set();
    const declarations = positions.map(() => {
      let name = randomVar(rng.randint(6, 12), rng);
      while (used.has(name)) name = randomVar(rng.randint(6, 12), rng);
      used.add(name);
      const value = randomVar(rng.randint(4, 10), rng);
      return `    var ${name} = '${value}';`;
    });
    const out = [];
    let idx = 0;
    for (let i = 0; i <= lines.length; i++) {
      while (idx < positions.length && positions[idx] === i) out.push(declarations[idx++]);
      if (i < lines.length) out.push(lines[i]);
    }
    return out.join("\n");
  }

  /* ------------------------------------------------------------------ *
   * Stage 7: dead code caves                                           *
   * ------------------------------------------------------------------ */
  const FALLBACK_SNIPPETS = [
    "var _unused0 = function (x) { return x * x; };",
    "var _unused1 = [1, 2, 3].map(function (n) { return n + 1; });",
    "var _unused2 = { a: 1, b: 2, c: function () { return this.a + this.b; } };",
    "var _unused3 = 'deadcode'.split('').reverse().join('');",
    "var _unused4 = function f(n) { return n <= 1 ? 1 : n * f(n - 1); };",
  ];

  function falseCondition(rng) {
    const letters = "abcdefghijklmnopqrstuvwxyz";
    const makers = [
      () => `if (${rng.randint(1, 100)} > ${rng.randint(101, 200)})`,
      () => `if (${rng.randint(1, 10)} === ${rng.randint(11, 20)})`,
      () =>
        `if ('${letters[rng.randint(0, 25)]}' === '${letters[rng.randint(0, 25)].toUpperCase()}')`,
      // always false in browsers AND Node (window/document never differ this way)
      () => "if (typeof window !== 'undefined' && typeof document === 'undefined')",
      () => `if (${rng.random().toFixed(2)} && false)`,
      () => `if (!true && ${rng.randint(0, 1)})`,
      () => `if ('${rng.choice(["true", "false"])}' === true)`,
      () => `if (Array.isArray(${rng.randint(1, 10)}))`,
      () => `if (${rng.randint(0, 10)} instanceof String)`,
      () => `if (null === ${rng.randint(0, 5)})`,
    ];
    return rng.choice(makers)();
  }

  function generateCodeCave(rng, corpus) {
    const body =
      corpus && corpus.length ? rng.choice(corpus) : rng.choice(FALLBACK_SNIPPETS);
    return `${falseCondition(rng)} {\n    ${body}\n}\n`;
  }

  function injectCodeCaves(js, numCaves, rng, corpus) {
    numCaves = numCaves == null ? 3 : numCaves;
    if (numCaves <= 0) return js;
    const lines = js.split("\n");
    let boundaries = safeBoundaries(js);
    for (let k = 0; k < numCaves && boundaries.length; k++) {
      const point = rng.choice(boundaries);
      const caveLines = generateCodeCave(rng, corpus).split("\n");
      lines.splice.apply(lines, [point, 0].concat(caveLines));
      const delta = caveLines.length;
      boundaries = boundaries
        .filter(function (b) { return b <= point; })
        .concat(boundaries
          .filter(function (b) { return b > point + delta; })
          .map(function (b) { return b + delta; }));
    }
    return lines.join("\n");
  }

  /* ------------------------------------------------------------------ *
   * Tokenizer + scope analysis (mirror of JsTokenizer.py)              *
   * ------------------------------------------------------------------ */
  const JS_KEYWORDS = new Set([
    "await", "break", "case", "catch", "continue", "debugger", "default",
    "delete", "do", "else", "finally", "for", "function", "if", "in",
    "instanceof", "new", "return", "switch", "this", "throw", "try",
    "typeof", "var", "void", "while", "let", "const", "null", "true",
    "false", "class", "extends", "super", "import", "export", "with",
    "yield", "static", "enum",
  ]);
  const JS_MULTI_OPS = [
    ">>>=", "===", "!==", ">>>", "<<=", ">>=", "**=", "...",
    "==", "!=", "<=", ">=", "&&", "||", "??", "?.", "++",
    "--", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=",
    "<<", ">>", "**", "=>",
  ];

  function UnsupportedJS(message) {
    this.message = message;
    this.name = "Unsupported";
  }

  function tokenizeJS(code) {
    const tokens = [];
    const NORMAL = 0, SQ = 1, DQ = 2, TPL = 3, BLOCK = 4, REGEX = 5, LINE = 6;
    let state = NORMAL;
    const tplStack = [];
    let i = 0;
    const n = code.length;
    let lastSig = "";
    let start = 0;

    while (i < n) {
      const ch = code[i];
      const nxt = i + 1 < n ? code[i + 1] : "";
      if (ch === " " || ch === "\t" || ch === "\r") { i += 1; continue; }
      if (ch === "\n") {
        if (state === LINE) state = NORMAL;
        else if (state === REGEX) state = NORMAL;
        else if (state === SQ || state === DQ)
          throw new UnsupportedJS("unterminated string literal");
        else if (state === BLOCK || state === TPL) { i += 1; continue; }
        tokens.push({ kind: "nl", text: "\n", start: i, end: i + 1 });
        i += 1;
        continue;
      }
      if (state === LINE) { i += 1; continue; }
      if (state === BLOCK) {
        if (ch === "*" && nxt === "/") { state = NORMAL; i += 2; } else i += 1;
        continue;
      }
      if (state === SQ || state === DQ) {
        const quote = state === SQ ? "'" : '"';
        if (ch === "\\") { i += 2; continue; }
        if (ch === quote) {
          state = NORMAL;
          tokens.push({ kind: "str", text: code.slice(start, i + 1), start: start, end: i + 1 });
          lastSig = ")";
          i += 1;
          continue;
        }
        i += 1;
        continue;
      }
      if (state === REGEX) {
        if (ch === "\\") { i += 2; continue; }
        if (ch === "[") {
          i += 1;
          while (i < n && code[i] !== "]") { if (code[i] === "\\") i += 1; i += 1; }
          i += 1;
          continue;
        }
        if (ch === "/") {
          state = NORMAL;
          i += 1;
          while (i < n && /[a-z]/i.test(code[i])) i += 1;
          tokens.push({ kind: "regex", text: code.slice(start, i), start: start, end: i });
          lastSig = ")";
          continue;
        }
        i += 1;
        continue;
      }
      if (state === TPL) {
        if (ch === "\\") { i += 2; continue; }
        if (ch === "`") {
          state = NORMAL;
          tokens.push({ kind: "tpl", text: code.slice(start, i + 1), start: start, end: i + 1 });
          lastSig = ")";
          i += 1;
          continue;
        }
        if (ch === "$" && nxt === "{") {
          tplStack.push(0);
          state = NORMAL;
          lastSig = "";
          i += 2;
          continue;
        }
        i += 1;
        continue;
      }
      start = i;
      if (ch === "/" && nxt === "/") { state = LINE; i += 2; continue; }
      if (ch === "/" && nxt === "*") { state = BLOCK; i += 2; continue; }
      if (ch === "/") {
        if (!lastSig || /[0-9A-Za-z]/.test(lastSig) || "_$)]}".indexOf(lastSig) !== -1) {
          // division
        } else {
          state = REGEX;
          i += 1;
          continue;
        }
      }
      if (ch === "'") { state = SQ; i += 1; continue; }
      if (ch === '"') { state = DQ; i += 1; continue; }
      if (ch === "`") { state = TPL; i += 1; continue; }
      if (ch === "}" && tplStack.length) {
        if (tplStack[tplStack.length - 1] === 0) {
          tplStack.pop();
          state = TPL;
          i += 1;
          continue;
        }
        tplStack[tplStack.length - 1] -= 1;
        tokens.push({ kind: "punct", text: "}", start: i, end: i + 1 });
        lastSig = "}";
        i += 1;
        continue;
      }
      if (/[A-Za-z_$]/.test(ch)) {
        let j = i + 1;
        while (j < n && /[0-9A-Za-z_$]/.test(code[j])) j += 1;
        const text = code.slice(i, j);
        tokens.push({ kind: JS_KEYWORDS.has(text) ? "kw" : "ident", text: text, start: i, end: j });
        lastSig = text;
        i = j;
        continue;
      }
      if (/[0-9]/.test(ch) || (ch === "." && /[0-9]/.test(nxt))) {
        let j = i + 1;
        while (j < n) {
          const c = code[j];
          if (/[0-9A-Za-z]/.test(c) || c === ".") j += 1;
          else if ((c === "+" || c === "-") && j > i && /[eE]/.test(code[j - 1])) j += 1;
          else break;
        }
        tokens.push({ kind: "num", text: code.slice(i, j), start: i, end: j });
        lastSig = "num";
        i = j;
        continue;
      }
      let matched = false;
      for (let k = 0; k < JS_MULTI_OPS.length; k++) {
        const op = JS_MULTI_OPS[k];
        if (code.substr(i, op.length) === op) {
          tokens.push({ kind: "punct", text: op, start: i, end: i + op.length });
          lastSig = op;
          i += op.length;
          matched = true;
          break;
        }
      }
      if (!matched) {
        tokens.push({ kind: "punct", text: ch, start: i, end: i + 1 });
        lastSig = ch;
        i += 1;
      }
    }
    if (state === SQ || state === DQ || state === REGEX || state === BLOCK)
      throw new UnsupportedJS("unterminated construct at end of input");
    return tokens;
  }

  function matchingJS(tokens, idx, openT, closeT) {
    openT = openT || "(";
    closeT = closeT || ")";
    let depth = 0;
    for (let j = idx; j < tokens.length; j++) {
      const t = tokens[j];
      if (t.kind !== "punct") continue;
      if (t.text === openT) depth += 1;
      else if (t.text === closeT) {
        depth -= 1;
        if (depth === 0) return j;
      }
    }
    throw new UnsupportedJS("unbalanced " + openT);
  }

  function matchingBackJS(tokens, idx, openT, closeT) {
    let depth = 0;
    for (let j = idx; j >= 0; j--) {
      const t = tokens[j];
      if (t.kind !== "punct") continue;
      if (t.text === closeT) depth += 1;
      else if (t.text === openT) {
        depth -= 1;
        if (depth === 0) return j;
      }
    }
    throw new UnsupportedJS("unbalanced " + closeT);
  }

  function applyRewritesJS(code, rewrites) {
    rewrites.sort(function (a, b) { return a[0] - b[0]; });
    let out = "";
    let last = 0;
    for (let k = 0; k < rewrites.length; k++) {
      out += code.slice(last, rewrites[k][0]) + rewrites[k][2];
      last = rewrites[k][1];
    }
    return out + code.slice(last);
  }

  function prevSigJS(tokens, idx) {
    let j = idx - 1;
    while (j >= 0 && (tokens[j].kind === "nl" || tokens[j].kind === "comment")) j -= 1;
    return j;
  }

  function paramNamesJS(tokens, openIdx, closeIdx) {
    // Only identifiers at the top level of the list are parameters; names
    // inside default-value expressions (e.g. `function f(a, b = base)`)
    // are references to outer scopes, not params.
    const params = [];
    let depth = 0;
    for (let k = openIdx + 1; k < closeIdx; k++) {
      const t = tokens[k];
      if (t.kind === "punct") {
        if (t.text === "{" || t.text === "[")
          throw new UnsupportedJS("destructuring parameter");
        if (t.text === "(" || t.text === "[") depth += 1;
        else if (t.text === ")" || t.text === "]") depth -= 1;
        continue;
      }
      if (t.kind === "ident" && !JS_KEYWORDS.has(t.text) && depth === 0) {
        let j = k - 1;
        while (j > openIdx && (tokens[j].kind === "nl" || tokens[j].kind === "comment")) j -= 1;
        const prev = j > openIdx ? tokens[j].text : null;
        if (prev === null || prev === "(" || prev === "," || prev === "...")
          params.push([t.text, k]);
      }
    }
    return params;
  }

  function makeScope(kind, parent) {
    return {
      kind: kind, parent: parent, decls: Object.create(null),
      children: [], startTok: 0, endTok: 0,
      lookup: function (name) {
        let s = this;
        while (s) {
          if (Object.prototype.hasOwnProperty.call(s.decls, name)) return s;
          s = s.parent;
        }
        return null;
      },
    };
  }

  function analyzeJS(code) {
    const tokens = tokenizeJS(code);
    for (let k = 0; k < tokens.length; k++) {
      const t = tokens[k];
      if (t.kind === "kw" && ["import", "export", "with", "yield", "class", "super"].indexOf(t.text) !== -1)
        throw new UnsupportedJS(t.text + " present");
      if (t.kind === "ident" && (t.text === "eval" || t.text === "async"))
        throw new UnsupportedJS(t.text + " present");
    }
    const root = makeScope("global", null);
    const stack = [root];
    const functions = [];
    const refs = new Array(tokens.length).fill(null);
    const pendingScopes = [];
    const n = tokens.length;

    function declare(scope, name, idx) {
      if (!Object.prototype.hasOwnProperty.call(scope.decls, name)) scope.decls[name] = idx;
    }

    function scanDeclaration(i, kwScope, hoist) {
      let declScope = kwScope;
      if (hoist) {
        while (declScope.kind !== "function" && declScope.parent) declScope = declScope.parent;
      }
      let j = i + 1;
      let expectName = true;
      let paren = 0, bracket = 0;
      while (j < n) {
        const tj = tokens[j];
        if (tj.kind === "punct") {
          if (tj.text === "(") paren += 1;
          else if (tj.text === ")") { paren -= 1; if (paren < 0) break; }
          else if (tj.text === "[") {
            if (bracket === 0 && paren === 0 && expectName)
              throw new UnsupportedJS("destructuring in declaration");
            bracket += 1;
          } else if (tj.text === "]") bracket -= 1;
          else if (tj.text === "{") {
            if (bracket === 0 && paren === 0 && expectName)
              throw new UnsupportedJS("destructuring in declaration");
            bracket += 1;
          } else if (tj.text === "}") {
            if (bracket === 0) break;
            bracket -= 1;
          } else if (tj.text === ";" && paren === 0 && bracket === 0) break;
          else if (tj.text === "," && paren === 0 && bracket === 0) {
            expectName = true;
            j += 1;
            continue;
          }
        } else if (tj.kind === "kw") {
          if ((tj.text === "in" || tj.text === "of") && !expectName && bracket === 0) break;
          if (["if", "for", "while", "return", "switch", "do", "throw", "else",
                "try", "function", "var", "let", "const", "break", "continue"].indexOf(tj.text) !== -1 &&
              paren === 0 && bracket === 0 && !expectName) break;
        } else if (tj.kind === "ident" && expectName && bracket === 0) {
          declare(declScope, tj.text, j);
          expectName = false;
        }
        j += 1;
      }
      return j;
    }

    let i = 0;
    while (i < n) {
      const t = tokens[i];
      refs[i] = stack[stack.length - 1];

      if (t.kind === "punct") {
        if (t.text === "=>") {
          let params = [];
          const p = prevSigJS(tokens, i);
          if (p >= 0) {
            if (tokens[p].text === ")") {
              const o = matchingBackJS(tokens, p, "(", ")");
              params = paramNamesJS(tokens, o, p);
            } else if (tokens[p].kind === "ident") {
              params = [[tokens[p].text, p]];
            }
          }
          const arrowScope = makeScope("function", stack[stack.length - 1]);
          stack[stack.length - 1].children.push(arrowScope);
          for (let k = 0; k < params.length; k++) {
            declare(arrowScope, params[k][0], params[k][1]);
            refs[params[k][1]] = arrowScope;
          }
          let j = i + 1;
          while (j < n && (tokens[j].kind === "nl" || tokens[j].kind === "comment")) j += 1;
          if (j < n && tokens[j].text === "{") {
            pendingScopes.push(arrowScope);
            i = j + 1;
            continue;
          }
          stack.push(arrowScope);
          let depth = 0;
          j = i + 1;
          while (j < n) {
            const tj = tokens[j];
            refs[j] = stack[stack.length - 1];
            if (tj.kind === "punct") {
              if (tj.text === "(" || tj.text === "[" || tj.text === "{") depth += 1;
              else if (tj.text === ")" || tj.text === "]" || tj.text === "}") {
                if (depth === 0) break;
                depth -= 1;
              } else if ((tj.text === "," || tj.text === ";") && depth === 0) break;
            } else if (tj.kind === "nl" && depth === 0) break;
            j += 1;
          }
          stack.pop();
          i = j;
          continue;
        }
        if (t.text === "{") {
          if (pendingScopes.length) stack.push(pendingScopes.pop());
          else {
            const b = makeScope("block", stack[stack.length - 1]);
            stack[stack.length - 1].children.push(b);
            stack.push(b);
          }
          i += 1;
          continue;
        }
        if (t.text === "}") {
          if (stack.length > 1) stack.pop();
          i += 1;
          continue;
        }
        i += 1;
        continue;
      }

      if (t.kind === "ident") { i += 1; continue; }

      if (t.kind === "kw") {
        const scope = stack[stack.length - 1];
        if (t.text === "function") {
          let j = i + 1;
          let nameIdx = null;
          if (j < n && tokens[j].kind === "ident") { nameIdx = j; j += 1; }
          while (j < n && (tokens[j].kind === "nl" || tokens[j].kind === "comment")) j += 1;
          if (j >= n || tokens[j].text !== "(") { i += 1; continue; }
          const close = matchingJS(tokens, j);
          const params = paramNamesJS(tokens, j, close);
          let bodyOpen = close + 1;
          while (bodyOpen < n && (tokens[bodyOpen].kind === "nl" || tokens[bodyOpen].kind === "comment")) bodyOpen += 1;
          if (bodyOpen >= n || tokens[bodyOpen].text !== "{") { i += 1; continue; }
          const bodyClose = matchingJS(tokens, bodyOpen, "{", "}");
          const fnScope = makeScope("function", scope);
          scope.children.push(fnScope);
          for (let k = 0; k < params.length; k++) {
            declare(fnScope, params[k][0], params[k][1]);
            refs[params[k][1]] = fnScope;
          }
          if (nameIdx !== null) declare(scope, tokens[nameIdx].text, nameIdx);
          functions.push({
            kind: "function", nameIdx: nameIdx, paramTokens: params,
            bodyOpen: bodyOpen, bodyClose: bodyClose, scope: fnScope, startTok: i,
          });
          stack.push(fnScope);
          i = bodyOpen + 1;
          continue;
        }
        if (t.text === "var") { i = scanDeclaration(i, scope, true); continue; }
        if (t.text === "let" || t.text === "const") { i = scanDeclaration(i, scope, false); continue; }
        i += 1;
        continue;
      }
      i += 1;
    }

    let lastScope = root;
    for (let k = 0; k < n; k++) {
      if (refs[k]) lastScope = refs[k];
      else refs[k] = lastScope;
    }
    return { tokens: tokens, functions: functions, root: root, refs: refs };
  }

  /* ------------------------------------------------------------------ *
   * Stage: numbers (mirror of NumberObfuscate.py)                      *
   * ------------------------------------------------------------------ */
  const PLAIN_INT_RE = /^[0-9]+$/;

  function numberForms(value, rng) {
    const forms = [
      "0x" + value.toString(16),
      "(" + (value + 1) + " - 1)",
      'parseInt("' + value.toString(16) + '", 16)',
      "(" + (value ^ 0x5a5a) + " ^ 0x5a5a)",
    ];
    const a = rng.randint(2, 9);
    const b = Math.floor(value / a);
    const c = value % a;
    if (c === 0) forms.push("(" + a + " * " + b + ")");
    forms.push("(" + b + " * " + a + " + " + c + ")");
    const d = rng.randint(1, Math.min(50, value));
    forms.push("(" + (value - d) + " + " + d + ")");
    return forms;
  }

  function obfuscateNumbersJS(jsCode, rng) {
    let tokens;
    try {
      tokens = analyzeJS(jsCode).tokens;
    } catch (e) {
      if (e instanceof UnsupportedJS) return jsCode;
      throw e;
    }
    const rewrites = [];
    for (let i = 0; i < tokens.length; i++) {
      const t = tokens[i];
      if (t.kind !== "num" || !PLAIN_INT_RE.test(t.text)) continue;
      let j = i - 1;
      while (j >= 0 && (tokens[j].kind === "nl" || tokens[j].kind === "comment")) j -= 1;
      const prev = j >= 0 ? tokens[j] : null;
      const safePrev = !prev || ["{", ",", "."].indexOf(prev.text) === -1;
      const value = parseInt(t.text, 10);
      if (safePrev && value >= 2 && value <= 99999) {
        const forms = numberForms(value, rng);
        rewrites.push([t.start, t.end, rng.choice(forms)]);
      }
    }
    return rewrites.length ? applyRewritesJS(jsCode, rewrites) : jsCode;
  }

  /* ------------------------------------------------------------------ *
   * Stage: stringarray (mirror of StringArray.py)                      *
   * ------------------------------------------------------------------ */
  const STR_CONTENT_RE = /^["']([\x20-\x21\x23-\x26\x28-\x5b\x5d-\x7e]{2,64})["']$/;
  const STR_SAFE_PREV = new Set([
    "(", "=", "return", "?", "[", "&&", "||", "??", "+", "!",
    "case", "typeof", "instanceof", "in", "of", "void", "delete",
    "=>", "==", "===", "!=", "!==", "<", ">", "<=", ">=", "&", "|",
    "^", "%", "*", "/", "-", "??=", "else", "do", "yield",
  ]);

  function genNameJS(rng, taken, prefix) {
    for (;;) {
      const name = prefix + rng.randint(0x1000, 0xFFFFF).toString(16);
      if (!taken.has(name)) { taken.add(name); return name; }
    }
  }

  function stringArrayJS(jsCode, rng) {
    let tokens;
    try {
      tokens = analyzeJS(jsCode).tokens;
    } catch (e) {
      if (e instanceof UnsupportedJS) return jsCode;
      throw e;
    }
    const taken = new Set();
    tokens.forEach(function (t) {
      if (t.kind === "ident" || t.kind === "kw") taken.add(t.text);
    });
    const eligible = [];
    for (let i = 0; i < tokens.length; i++) {
      const t = tokens[i];
      if (t.kind !== "str") continue;
      const m = STR_CONTENT_RE.exec(t.text);
      if (!m) continue;
      let j = i - 1;
      while (j >= 0 && (tokens[j].kind === "nl" || tokens[j].kind === "comment")) j -= 1;
      const prev = j >= 0 ? tokens[j] : null;
      if (!prev || ((prev.kind === "punct" || prev.kind === "kw") && STR_SAFE_PREV.has(prev.text)))
        eligible.push([i, m[1]]);
    }
    if (eligible.length < 2) return jsCode;

    const strings = [];
    const index = Object.create(null);
    eligible.forEach(function (pair) {
      const content = pair[1];
      if (!(content in index)) { index[content] = strings.length; strings.push(content); }
    });
    const order = strings.map(function (_, k) { return k; });
    for (let k = order.length - 1; k > 0; k--) {
      const j2 = rng.randint(0, k);
      const tmp = order[k];
      order[k] = order[j2];
      order[j2] = tmp;
    }
    const shuffled = order.map(function (k) { return strings[k]; });
    const position = new Array(strings.length);
    order.forEach(function (original, pos) { position[original] = pos; });

    const arrName = genNameJS(rng, taken, "_0xs");
    const decName = genNameJS(rng, taken, "_0xd");
    const rewrites = eligible.map(function (pair) {
      const t = tokens[pair[0]];
      return [t.start, t.end, decName + "(0x" + position[index[pair[1]]].toString(16) + ")"];
    });
    const arrayJs = shuffled.map(function (s) { return '"' + s + '"'; }).join(", ");
    const prelude = "var " + arrName + " = [" + arrayJs + "];\n" +
      "var " + decName + " = function (i) { return " + arrName + "[i]; };\n";
    return prelude + applyRewritesJS(jsCode, rewrites);
  }

  /* ------------------------------------------------------------------ *
   * Stage: rename (mirror of RenameIdentifiers.py)                     *
   * ------------------------------------------------------------------ */
  function genRenameJS(rng, taken) {
    for (;;) {
      const name = "_0x" + rng.randint(0x100, 0xFFFFFFF).toString(16);
      if (!taken.has(name) && !JS_KEYWORDS.has(name)) { taken.add(name); return name; }
    }
  }

  function renameIdentifiersJS(jsCode, rng) {
    let analysis;
    try {
      analysis = analyzeJS(jsCode);
    } catch (e) {
      if (e instanceof UnsupportedJS) return jsCode;
      throw e;
    }
    const tokens = analysis.tokens;
    const refs = analysis.refs;
    const root = analysis.root;
    const taken = new Set();
    tokens.forEach(function (t) {
      if (t.kind === "ident" || t.kind === "kw") taken.add(t.text);
    });
    const stringNames = new Set();
    tokens.forEach(function (t) {
      if (t.kind === "str" && t.text.length >= 4) {
        const inner = t.text.slice(1, -1);
        if (/^[A-Za-z_$][\w$]*$/.test(inner)) stringNames.add(inner);
      }
    });

    // collect declarations and assign fresh names
    const declList = [];
    const seen = new Set();
    (function walk(scope) {
      if (seen.has(scope)) return;
      seen.add(scope);
      Object.keys(scope.decls).forEach(function (name) {
        declList.push([scope, name, scope.decls[name]]);
      });
      scope.children.forEach(walk);
    })(root);
    declList.forEach(function (d) {
      if (d[0].kind === "global" || stringNames.has(d[1])) return;
      d.push(genRenameJS(rng, taken));
    });

    const rewrites = [];
    for (let i = 0; i < tokens.length; i++) {
      const t = tokens[i];
      if (t.kind !== "ident") continue;
      let scope = refs[i];
      let newName = null;
      while (scope) {
        if (Object.prototype.hasOwnProperty.call(scope.decls, t.text)) {
          for (let d = 0; d < declList.length; d++) {
            if (declList[d][0] === scope && declList[d][1] === t.text) {
              newName = declList[d][3] || null;
              break;
            }
          }
          break;
        }
        scope = scope.parent;
      }
      if (!newName) continue;
      let j = i - 1;
      while (j >= 0 && (tokens[j].kind === "nl" || tokens[j].kind === "comment")) j -= 1;
      if (j >= 0 && tokens[j].text === ".") continue;
      j = i + 1;
      while (j < tokens.length && (tokens[j].kind === "nl" || tokens[j].kind === "comment")) j += 1;
      if (j < tokens.length && tokens[j].text === ":") {
        let k = i - 1;
        while (k >= 0 && (tokens[k].kind === "nl" || tokens[k].kind === "comment")) k -= 1;
        const prevText = k >= 0 ? tokens[k].text : null;
        if (prevText === "{" || prevText === "," || prevText === ";" ||
            prevText === "}" || prevText === null) continue;
      }
      rewrites.push([t.start, t.end, newName]);
    }
    return rewrites.length ? applyRewritesJS(jsCode, rewrites) : jsCode;
  }

  /* ------------------------------------------------------------------ *
   * Stage: flatten (mirror of FlattenControlFlow.py)                   *
   * ------------------------------------------------------------------ */
  const FLATTEN_MIN = 2, FLATTEN_MAX = 40;

  function skipNoiseJS(tokens, i, end) {
    while (i < end && (tokens[i].kind === "nl" || tokens[i].kind === "comment")) i += 1;
    return i;
  }

  function toSemicolonJS(tokens, i, end) {
    let paren = 0, bracket = 0, brace = 0;
    while (i < end) {
      const t = tokens[i];
      if (t.kind === "punct") {
        if (t.text === "(") paren += 1;
        else if (t.text === "[") bracket += 1;
        else if (t.text === "{") brace += 1;
        else if (t.text === ")") paren -= 1;
        else if (t.text === "]") bracket -= 1;
        else if (t.text === "}") {
          brace -= 1;
          if (paren < 0 || bracket < 0 || brace < 0) return i;
        } else if (t.text === ";" && paren === 0 && bracket === 0 && brace === 0)
          return i + 1;
      } else if (t.kind === "kw" && paren === 0 && bracket === 0 && brace === 0) {
        if (["if", "for", "while", "switch", "return", "var",
             "let", "const", "do", "try"].indexOf(t.text) !== -1) {
          return i; // next statement begins (missing semicolon case)
        }
        if (t.text === "function") {
          // a function *declaration* starts a statement; a function
          // *expression* continues one (it follows =, (, return, ...)
          let j = i - 1;
          while (j >= 0 && (tokens[j].kind === "nl" || tokens[j].kind === "comment")) j -= 1;
          const prev = j >= 0 ? tokens[j].text : null;
          if (prev === null || prev === ";" || prev === "{" || prev === "}") return i;
        }
      }
      i += 1;
    }
    return i;
  }

  function splitOneJS(tokens, i, end) {
    const t = tokens[i];
    if (t.kind === "punct" && t.text === ";") return i + 1;
    if (t.kind === "punct" && t.text === "{")
      return matchingJS(tokens, i, "{", "}") + 1;
    if (t.kind === "kw") {
      const kw = t.text;
      if (kw === "function") {
        let j = i + 1;
        if (j < end && tokens[j].kind === "ident") j += 1;
        j = skipNoiseJS(tokens, j, end);
        const close = matchingJS(tokens, j);
        const body = skipNoiseJS(tokens, close + 1, end);
        return matchingJS(tokens, body, "{", "}") + 1;
      }
      if (kw === "if" || kw === "for" || kw === "while" || kw === "switch" || kw === "catch") {
        let j = skipNoiseJS(tokens, i + 1, end);
        if (j < end && tokens[j].text === "(") j = matchingJS(tokens, j) + 1;
        j = skipNoiseJS(tokens, j, end);
        j = splitOneJS(tokens, j, end);
        j = skipNoiseJS(tokens, j, end);
        if (kw === "if" && j < end && tokens[j].kind === "kw" && tokens[j].text === "else") {
          j = skipNoiseJS(tokens, j + 1, end);
          j = splitOneJS(tokens, j, end);
        }
        return j;
      }
      if (kw === "try") {
        let j = skipNoiseJS(tokens, i + 1, end);
        j = splitOneJS(tokens, j, end);
        for (;;) {
          j = skipNoiseJS(tokens, j, end);
          if (j < end && tokens[j].kind === "kw" &&
              (tokens[j].text === "catch" || tokens[j].text === "finally")) {
            j = skipNoiseJS(tokens, j + 1, end);
            if (j < end && tokens[j].text === "(") j = matchingJS(tokens, j) + 1;
            j = skipNoiseJS(tokens, j, end);
            j = splitOneJS(tokens, j, end);
          } else break;
        }
        return j;
      }
      if (kw === "do") {
        let j = skipNoiseJS(tokens, i + 1, end);
        j = splitOneJS(tokens, j, end);
        j = skipNoiseJS(tokens, j, end);
        if (j < end && tokens[j].kind === "kw" && tokens[j].text === "while") {
          j = skipNoiseJS(tokens, j + 1, end);
          if (j < end && tokens[j].text === "(") j = matchingJS(tokens, j) + 1;
          j = skipNoiseJS(tokens, j, end);
          if (j < end && tokens[j].text === ";") j += 1;
        }
        return j;
      }
      if (kw === "var" || kw === "let" || kw === "const" || kw === "return" ||
          kw === "throw" || kw === "debugger")
        return toSemicolonJS(tokens, i + 1, end);
      if (kw === "break" || kw === "continue") {
        let j = skipNoiseJS(tokens, i + 1, end);
        if (j < end && tokens[j].kind === "ident") j += 1;
        j = skipNoiseJS(tokens, j, end);
        if (j < end && tokens[j].text === ";") j += 1;
        return j;
      }
      return toSemicolonJS(tokens, i + 1, end);
    }
    if (t.kind === "ident") {
      const j = skipNoiseJS(tokens, i + 1, end);
      if (j < end && tokens[j].text === ":") {
        const k = skipNoiseJS(tokens, j + 1, end);
        return splitOneJS(tokens, k, end);
      }
    }
    // expression statement: count from the first token itself, otherwise a
    // leading ( or [ makes the matching closer look unmatched and the
    // statement gets cut in half (e.g. IIFEs, array-led expressions)
    return toSemicolonJS(tokens, i, end);
  }

  function splitStatementsJS(tokens, start, end) {
    const stmts = [];
    let i = start;
    for (;;) {
      i = skipNoiseJS(tokens, i, end);
      if (i >= end) break;
      const nxt = splitOneJS(tokens, i, end);
      if (nxt <= i) throw new UnsupportedJS("statement splitter made no progress");
      stmts.push([i, nxt]);
      i = nxt;
    }
    return stmts;
  }

  function flattenableJS(tokens, stmts) {
    for (let s = 0; s < stmts.length; s++) {
      const start = stmts[s][0], end = stmts[s][1];
      const t = tokens[start];
      if (t.kind === "kw" && (t.text === "try" || t.text === "function"))
        return false;
      if (t.kind === "kw" && (t.text === "let" || t.text === "const"))
        // lexical declarations move into switch-case clauses, where their
        // TDZ/scoping changes (ReferenceError or wrong value)
        return false;
      if (t.kind === "ident") {
        const j = skipNoiseJS(tokens, start + 1, end);
        if (j < end && tokens[j].text === ":") return false;
      }
    }
    return true;
  }

  function flattenFunctionJS(code, tokens, fn, taken, rng) {
    const stmts = splitStatementsJS(tokens, fn.bodyOpen + 1, fn.bodyClose);
    if (stmts.length < FLATTEN_MIN || stmts.length > FLATTEN_MAX) return null;
    if (!flattenableJS(tokens, stmts)) return null;

    function fresh(base) {
      let name = base;
      while (taken.has(name)) name = base + rng.randint(0x10, 0xFFFF).toString(16);
      taken.add(name);
      return name;
    }
    const st = fresh("__st"), dn = fresh("__dn"), rt = fresh("__rt");
    const parts = [];
    for (let k = 0; k < stmts.length; k++) {
      const s = stmts[k][0], e = stmts[k][1];
      const src = code.slice(tokens[s].start, tokens[e - 1].end);
      const head = src.replace(/^\s+/, "");
      if (head.indexOf("return") === 0) {
        let rest = head.slice("return".length).trim();
        let inner;
        if (rest.charAt(0) === ";") inner = st + " = " + stmts.length + "; break;";
        else {
          if (rest.charAt(rest.length - 1) === ";") rest = rest.slice(0, -1);
          inner = rt + " = " + rest + "; " + st + " = " + stmts.length + "; break;";
        }
        parts.push("            case " + k + ": " + inner);
      } else {
        parts.push("            case " + k + ": " + src + "\n" + st + " = " + (k + 1) + "; break;");
      }
    }
    const newBody = "{\n    var " + st + " = 0, " + dn + " = false, " + rt + ";\n" +
      "    while (!" + dn + ") {\n" +
      "        switch (" + st + ") {\n" +
      parts.join("\n") + "\n" +
      "            default: " + dn + " = true;\n" +
      "        }\n" +
      "    }\n" +
      "    return " + rt + ";\n" +
      "}";
    return [tokens[fn.bodyOpen].start, tokens[fn.bodyClose].end, newBody];
  }

  function flattenControlFlowJS(jsCode, rng) {
    rng = rng || new Rng(null);
    let analysis;
    try {
      analysis = analyzeJS(jsCode);
    } catch (e) {
      if (e instanceof UnsupportedJS) return jsCode;
      throw e;
    }
    const tokens = analysis.tokens;
    const taken = new Set();
    tokens.forEach(function (t) {
      if (t.kind === "ident" || t.kind === "kw") taken.add(t.text);
    });
    const rewrites = [];
    analysis.functions.forEach(function (fn) {
      let r = null;
      try {
        r = flattenFunctionJS(jsCode, tokens, fn, taken, rng);
      } catch (e) {
        if (!(e instanceof UnsupportedJS)) throw e;
      }
      if (r) rewrites.push(r);
    });
    if (!rewrites.length) return jsCode;
    const kept = [];
    rewrites.sort(function (a, b) { return a[0] - b[0]; });
    rewrites.forEach(function (r) {
      const overlaps = kept.some(function (k) { return !(r[1] <= k[0] || r[0] >= k[1]); });
      if (!overlaps) kept.push(r);
    });
    kept.sort(function (a, b) { return b[0] - a[0]; });
    return applyRewritesJS(jsCode, kept);
  }

  /* ------------------------------------------------------------------ *
   * Stage: proxy (mirror of GlobalProxy.py)                            *
   * ------------------------------------------------------------------ */
  const PROXY_GLOBALS = new Set([
    "console", "window", "document", "globalThis", "self", "Math", "JSON",
    "Object", "Array", "String", "Number", "Boolean", "Symbol", "parseInt",
    "parseFloat", "isNaN", "isFinite", "Date", "RegExp", "Error",
    "TypeError", "RangeError", "Promise", "Map", "Set", "Reflect",
  ]);

  function prologueEndJS(tokens) {
    let i = 0;
    const n = tokens.length;
    for (;;) {
      let j = i;
      while (j < n && (tokens[j].kind === "nl" || tokens[j].kind === "comment")) j += 1;
      if (j < n && tokens[j].kind === "str") {
        let k = j + 1;
        while (k < n && (tokens[k].kind === "nl" || tokens[k].kind === "comment")) k += 1;
        if (k < n && tokens[k].text === ";") { i = k + 1; continue; }
      }
      break;
    }
    return i;
  }

  function aliasGlobalsJS(jsCode, rng) {
    let analysis;
    try {
      analysis = analyzeJS(jsCode);
    } catch (e) {
      if (e instanceof UnsupportedJS) return jsCode;
      throw e;
    }
    const tokens = analysis.tokens;
    const root = analysis.root;
    const taken = new Set();
    tokens.forEach(function (t) {
      if (t.kind === "ident" || t.kind === "kw") taken.add(t.text);
    });
    const uses = Object.create(null);
    const assigned = new Set();
    for (let i = 0; i < tokens.length; i++) {
      const t = tokens[i];
      if (t.kind !== "ident" || !PROXY_GLOBALS.has(t.text)) continue;
      if (root.lookup(t.text)) continue;
      let j = i + 1;
      while (j < tokens.length && (tokens[j].kind === "nl" || tokens[j].kind === "comment")) j += 1;
      if (j < tokens.length && ["=", "+=", "-=", "++", "--"].indexOf(tokens[j].text) !== -1) {
        assigned.add(t.text);
        continue;
      }
      let k = i - 1;
      while (k >= 0 && (tokens[k].kind === "nl" || tokens[k].kind === "comment")) k -= 1;
      if (k >= 0 && tokens[k].text === ".") continue;
      if (!uses[t.text]) uses[t.text] = [];
      uses[t.text].push(i);
    }
    const names = Object.keys(uses).filter(function (name) { return !assigned.has(name); });
    if (!names.length) return jsCode;
    const aliases = {};
    names.forEach(function (name) { aliases[name] = genNameJS(rng, taken, "_0g"); });
    const rewrites = [];
    names.forEach(function (name) {
      uses[name].forEach(function (i) {
        rewrites.push([tokens[i].start, tokens[i].end, aliases[name]]);
      });
    });
    const decl = "var " + names.sort().map(function (n) { return aliases[n] + " = " + n; }).join(", ") + ";";
    const body = applyRewritesJS(jsCode, rewrites);
    try {
      const a2 = analyzeJS(body);
      const at = prologueEndJS(a2.tokens);
      const pos = at < a2.tokens.length ? a2.tokens[at].start : body.length;
      return body.slice(0, pos) + "\n" + decl + "\n" + body.slice(pos);
    } catch (e) {
      if (e instanceof UnsupportedJS) return decl + "\n" + body;
      throw e;
    }
  }

  /* ------------------------------------------------------------------ *
   * Stage: opaque (mirror of OpaqueWrap.py)                            *
   * ------------------------------------------------------------------ */
  function trueConditionsJS(rng) {
    return [
      "!![]", "typeof [] === 'object'", "1 !== 0", "[].length === 0",
      "(function () { return 1; })()", "Math.max(1, 2) > 1",
      "parseInt('10', 10) === 10", "null == undefined", "'b' > 'a'",
      "({}).constructor === Object", "[0].concat(1).length > 1",
      "typeof 'x' === typeof 'y'", "isNaN(+'not-a-number')",
      rng.randint(2, 9) + " > " + rng.randint(0, 1),
      "('' + 0.5).indexOf('.') !== -1",
    ];
  }

  function wrapOneStatement(code, tokens, start, end, rng) {
    const src = code.slice(tokens[start].start, tokens[end - 1].end);
    if (src.length > 400) return null;
    const head = src.replace(/^\s+/, "");
    if (/^(let |const |var |function|return|throw|if|for|while|do|switch|try|break|continue|debugger|\{)/.test(head)) return null;
    if (head.indexOf("//") === 0 || head.indexOf("/*") === 0) return null;
    const j = skipNoiseJS(tokens, start + 1, end);
    if (tokens[start].kind === "ident" && j < end && tokens[j].text === ":") return null;
    const cond = rng.choice(trueConditionsJS(rng));
    return [tokens[start].start, tokens[end - 1].end,
            "if (" + cond + ") {\n" + src + "\n}"];
  }

  function wrapOpaqueJS(jsCode, probability, rng) {
    rng = rng || new Rng(null);
    probability = probability == null ? 0.35 : probability;
    let analysis;
    try {
      analysis = analyzeJS(jsCode);
    } catch (e) {
      if (e instanceof UnsupportedJS) return jsCode;
      throw e;
    }
    const tokens = analysis.tokens;
    // Wrap top-level statements only. Function bodies are covered by the
    // flatten stage, and mixing body ranges with top-level ranges overlaps
    // for function expressions assigned to variables.
    const outermost = [];
    try {
      splitStatementsJS(tokens, 0, tokens.length).forEach(function (se) {
        outermost.push(se);
      });
    } catch (e) {
      if (!(e instanceof UnsupportedJS)) throw e;
    }
    const rewrites = [];
    outermost.forEach(function (range) {
      let stmts;
      try {
        stmts = splitStatementsJS(tokens, range[0], range[1]);
      } catch (e) {
        if (e instanceof UnsupportedJS) return;
        throw e;
      }
      stmts.forEach(function (se) {
        if (rng.random() >= probability) return;
        const r = wrapOneStatement(jsCode, tokens, se[0], se[1], rng);
        if (r) rewrites.push(r);
      });
    });
    if (!rewrites.length) return jsCode;
    rewrites.sort(function (a, b) { return b[0] - a[0]; });
    return applyRewritesJS(jsCode, rewrites);
  }

  /* ------------------------------------------------------------------ *
   * Linter (mirror of JsLint.py, browser-safe subset)                  *
   * ------------------------------------------------------------------ */
  function lintJS(code) {
    const findings = [];
    if (code.indexOf("#!") === 0)
      findings.push({ level: "warn", message: "shebang line is not supported by the Function wrapper" });
    if (code.length > 512 * 1024)
      findings.push({ level: "warn", message: "payload exceeds the 512 KB API limit" });
    let analysis = null;
    try {
      analysis = analyzeJS(code);
    } catch (e) {
      if (e instanceof UnsupportedJS)
        findings.push({ level: "info", message: "restricted constructs present (" + e.message + "): some stages will skip this payload" });
      return findings;
    }
    const tokens = analysis.tokens;
    const has = function (kw) {
      return tokens.some(function (t) { return t.kind === "kw" && t.text === kw; });
    };
    if (has("import"))
      findings.push({ level: "warn", message: "static import found: the Function wrapper cannot execute modules" });
    if (has("export"))
      findings.push({ level: "warn", message: "static export found: the Function wrapper cannot execute modules" });
    let nonAscii = 0;
    for (let k = 0; k < code.length; k++) if (code.charCodeAt(k) > 0x7F) nonAscii += 1;
    if (nonAscii)
      findings.push({ level: "info", message: nonAscii + " non-ASCII char(s): fully supported" });
    return findings;
  }

  /* ------------------------------------------------------------------ *
   * Entropy + full pipeline                                            *
   * ------------------------------------------------------------------ */
  function shannonEntropy(str) {
    if (!str.length) return 0;
    const counts = new Map();
    for (const ch of str) counts.set(ch, (counts.get(ch) || 0) + 1);
    let ent = 0;
    for (const c of counts.values()) {
      const p = c / str.length;
      ent -= p * Math.log2(p);
    }
    return ent;
  }

  const STAGES = ["rename", "flatten", "numbers", "stringarray", "proxy", "opaque",
                  "base64", "chunks", "varsplit", "strings", "comments",
                  "declarations", "deadcode"];
  const PREREQUISITES = { varsplit: ["chunks"] };

  /*
   * runPipeline(code, options) -> { output, stats }
   * options: { stages, seed, declarationCount, caveCount, stringRatio,
   *            commentProbability, corpus }
   */
  function runPipeline(code, options) {
    options = options || {};
    const stages = options.stages || STAGES;
    const rng = new Rng(options.seed);
    const unknown = stages.filter((s) => !STAGES.includes(s));
    if (unknown.length) throw new Error("Unknown stage(s): " + unknown.join(", "));
    const seen = new Set();
    for (const stage of stages) {
      const prereqs = PREREQUISITES[stage] || [];
      for (const pre of prereqs) {
        if (!seen.has(pre))
          throw new Error("stage '" + stage + "' requires stage '" + pre + "' to run first");
      }
      seen.add(stage);
    }
    const newStageRng = () => new Rng(options.seed == null ? null : options.seed + 7919);

    const stats = [];
    let js = code;
    // corpus snippets come from the server unfiltered; reject any that do
    // not parse, the same way the Python stage rejects bad corpus files.
    const corpus = options.corpus
      ? options.corpus.filter(function (s) { return typeof s === "string" && bracesBalanced(s); })
      : null;
    for (const stage of stages) {
      const before = js.length;
      if (stage === "rename") js = renameIdentifiersJS(js, newStageRng());
      else if (stage === "flatten") js = flattenControlFlowJS(js, newStageRng());
      else if (stage === "numbers") js = obfuscateNumbersJS(js, newStageRng());
      else if (stage === "stringarray") js = stringArrayJS(js, newStageRng());
      else if (stage === "proxy") js = aliasGlobalsJS(js, newStageRng());
      else if (stage === "opaque") js = wrapOpaqueJS(js, null, newStageRng());
      else if (stage === "base64") js = jsToBase64Wrapper(js);
      else if (stage === "chunks") js = obfuscateEncodedJs(jsToBase64(js), rng);
      else if (stage === "varsplit") js = splitChunkVariables(js, rng);
      else if (stage === "strings")
        js = escapeStrings(js, options.stringRatio == null ? 0.8 : options.stringRatio, rng);
      else if (stage === "comments")
        js = addRandomComments(
          js, options.commentProbability == null ? 0.15 : options.commentProbability, rng
        );
      else if (stage === "declarations")
        js = injectRandomDeclarations(
          js, options.declarationCount == null ? 1500 : options.declarationCount, rng
        );
      else if (stage === "deadcode")
        js = injectCodeCaves(
          js, options.caveCount == null ? 420 : options.caveCount, rng, corpus
        );
      stats.push({ stage, before, after: js.length, entropy: shannonEntropy(js) });
    }
    return { output: js, stats };
  }

  return {
    Rng,
    STAGES,
    FALLBACK_SNIPPETS,
    b64encode,
    jsToBase64,
    jsToBase64Wrapper,
    splitBase64,
    obfuscateEncodedJs,
    extractArray,
    splitChunkVariables,
    escapeStrings,
    addRandomComments,
    injectRandomDeclarations,
    falseCondition,
    injectCodeCaves,
    safeBoundaries,
    bracesBalanced,
    shannonEntropy,
    renameIdentifiersJS,
    flattenControlFlowJS,
    obfuscateNumbersJS,
    stringArrayJS,
    aliasGlobalsJS,
    wrapOpaqueJS,
    lintJS,
    runPipeline,
  };
});
