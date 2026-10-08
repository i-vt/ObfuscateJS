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
    return `eval(atob("${jsToBase64(code)}"));`;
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
    const arrVar = randomVar(6, rng);
    const joinerVar = randomVar(6, rng);
    const atobVar = randomVar(6, rng);
    const funcVar = randomVar(6, rng);
    const arrayJs = "[" + chunks.map((c) => `"${c}"`).join(",") + "]";
    return (
      "(function() {\n" +
      `    var ${arrVar} = ${arrayJs};\n` +
      `    var ${joinerVar} = ${arrVar}.join("");\n` +
      `    var ${atobVar} = this["\\x61\\x74\\x6f\\x62"];\n` +
      `    var ${funcVar} = Function;\n` +
      `    ${funcVar}(${atobVar}(${joinerVar}))();\n` +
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
  const STRING_RE = /(["'])([^\\"'\n\x00-\x1f\x7f]{2,120})\1/g;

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
    return js.replace(STRING_RE, (whole, quote, content) => {
      if (rng.random() < ratio) return quote + escapeStringContent(content, rng) + quote;
      return whole;
    });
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
    const out = [];
    for (const line of js.split("\n")) {
      if (FUNCTION_PATTERN.test(line) || rng.random() < probability) {
        out.push("// " + randomWords(rng));
      }
      out.push(line);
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
    const positions = rng
      .choices(Array.from({ length: lines.length + 1 }, (_, i) => i), count)
      .sort((a, b) => a - b);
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
    const lines = js.split("\n");
    if (!lines.length) return js;
    const points = rng
      .choices(Array.from({ length: lines.length }, (_, i) => i), numCaves)
      .sort((a, b) => a - b);
    for (let i = 0; i < points.length; i++) {
      lines.splice(points[i] + i, 0, generateCodeCave(rng, corpus));
    }
    return lines.join("\n");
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

  const STAGES = ["base64", "chunks", "varsplit", "strings", "comments", "declarations", "deadcode"];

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

    const stats = [];
    let js = code;
    for (const stage of stages) {
      const before = js.length;
      if (stage === "base64") js = jsToBase64Wrapper(js);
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
          js, options.caveCount == null ? 420 : options.caveCount, rng, options.corpus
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
    shannonEntropy,
    runPipeline,
  };
});
