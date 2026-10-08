/* app.js — UI controller for OBFUSCATEJS.SYS (client-side, no backend needed) */
(function () {
  "use strict";

  const O = window.ObfuscateJS;
  const $ = (id) => document.getElementById(id);

  const SAMPLE = [
    "// sample payload — paste your own",
    "function fib(n) {",
    "    return n <= 1 ? n : fib(n - 1) + fib(n - 2);",
    "}",
    'var secret = "sensitive-string-123";',
    'console.log("fib(10) =", fib(10));',
    'console.log("payload:", secret);',
    "",
  ].join("\n");

  /* ---------------------------------------------------------------- *
   * Corpus: real deadcode snippets when served by server.py,         *
   * otherwise the built-in fallback set.                             *
   * ---------------------------------------------------------------- */
  let corpus = O.FALLBACK_SNIPPETS;
  fetch("/api/corpus?n=12")
    .then((r) => (r.ok ? r.json() : Promise.reject()))
    .then((data) => {
      if (Array.isArray(data.snippets) && data.snippets.length) {
        corpus = data.snippets;
        $("corpus-count").textContent = data.total != null ? data.total + " files" : "remote";
      }
    })
    .catch(() => {
      $("corpus-count").textContent = corpus.length + " embedded";
    });

  /* ---------------------------------------------------------------- *
   * Boot sequence: typed lines, then the interface is released       *
   * ---------------------------------------------------------------- */
  const BOOT_LINES = [
    "> boot obfuscatejs.sys ........ OK",
    "> load pipeline.module ........ 7 stages",
    "> calibrate phosphor .......... 100%",
    "> render interface ............ OK",
    "",
    "> access granted_",
  ];
  (function boot() {
    const el = $("boot-text");
    let li = 0;
    function typeLine() {
      if (li >= BOOT_LINES.length) {
        setTimeout(() => $("boot").classList.add("done"), 260);
        return;
      }
      const line = BOOT_LINES[li++];
      let ci = 0;
      const tick = setInterval(() => {
        el.textContent = BOOT_LINES.slice(0, li - 1).join("\n") +
          (li > 1 ? "\n" : "") + line.slice(0, ++ci);
        if (ci >= line.length) {
          clearInterval(tick);
          setTimeout(typeLine, 60);
        }
      }, 9);
    }
    typeLine();
    $("boot").addEventListener("click", () => $("boot").classList.add("done"));
  })();

  /* ---------------------------------------------------------------- *
   * Clock (UTC)                                                      *
   * ---------------------------------------------------------------- */
  setInterval(() => {
    $("clock").textContent = new Date().toISOString().slice(11, 19) + "Z";
  }, 1000);

  /* ---------------------------------------------------------------- *
   * Stage list with toggle markers                                   *
   * ---------------------------------------------------------------- */
  const stageEls = new Map();
  O.STAGES.forEach((name, i) => {
    const row = document.createElement("label");
    row.className = "stage-row on";
    row.innerHTML =
      `<input type="checkbox" checked>` +
      `<span class="stage-marker"></span>` +
      `<span class="stage-name">${name}</span>` +
      `<span class="stage-num">0${i + 1}</span>`;
    row.querySelector("input").addEventListener("change", (e) => {
      row.classList.toggle("on", e.target.checked);
      row.classList.toggle("off", !e.target.checked);
    });
    $("stage-list").appendChild(row);
    stageEls.set(name, row);
  });
  const selectedStages = () =>
    O.STAGES.filter((s) => stageEls.get(s).querySelector("input").checked);

  /* ---------------------------------------------------------------- *
   * Parameter readouts                                               *
   * ---------------------------------------------------------------- */
  [["seed"], ["declarations"], ["caves"], ["string-ratio"], ["comment-prob"]].forEach(([id]) => {
    const input = $(id), out = $(id + "-out");
    const sync = () => {
      out.textContent = id.includes("ratio") || id.includes("prob")
        ? Number(input.value).toFixed(2)
        : input.value;
    };
    input.addEventListener("input", sync);
    sync();
  });

  /* ---------------------------------------------------------------- *
   * Editor gutters + cursor position                                 *
   * ---------------------------------------------------------------- */
  function bindEditor(ta, gutter) {
    const render = () => {
      const n = ta.value.split("\n").length;
      if (gutter.childElementCount !== n) {
        gutter.innerHTML = Array.from({ length: n }, (_, i) => `<div>${i + 1}</div>`).join("");
      }
      gutter.scrollTop = ta.scrollTop;
    };
    ta.addEventListener("input", render);
    ta.addEventListener("scroll", () => (gutter.scrollTop = ta.scrollTop));
    render();
  }
  bindEditor($("input"), $("in-gutter"));
  bindEditor($("output"), $("out-gutter"));

  $("input").addEventListener("keyup", updatePos);
  $("input").addEventListener("click", updatePos);
  function updatePos() {
    const ta = $("input");
    const upto = ta.value.slice(0, ta.selectionStart);
    const line = upto.split("\n").length;
    const col = upto.length - upto.lastIndexOf("\n");
    $("stat-pos").textContent = line + ":" + col;
  }

  /* ---------------------------------------------------------------- *
   * Stats                                                            *
   * ---------------------------------------------------------------- */
  const byteLen = (s) => new TextEncoder().encode(s).length;
  const fmtBytes = (n) =>
    n >= 1e6 ? (n / 1e6).toFixed(2) + " MB" : n >= 1e3 ? (n / 1e3).toFixed(1) + " KB" : n + " B";

  function updateStats(input, output) {
    const bi = byteLen(input), bo = byteLen(output);
    $("stat-in").textContent = fmtBytes(bi);
    $("stat-out").textContent = fmtBytes(bo);
    $("stat-ratio").textContent = "×" + (bi ? (bo / bi).toFixed(1) : "0.0");
    $("stat-entropy").textContent =
      O.shannonEntropy(input).toFixed(2) + " → " + O.shannonEntropy(output).toFixed(2) + " b/B";
  }

  /* ---------------------------------------------------------------- *
   * Engine: browser (client-side JS port) or server (REST API)       *
   * ---------------------------------------------------------------- */
  let engine = "browser";
  $("engine-btn").addEventListener("click", () => {
    engine = engine === "browser" ? "server" : "browser";
    $("engine-btn").textContent = "engine: " + engine;
  });

  async function runOnServer(input, opts, stages) {
    const resp = await fetch("/api/obfuscate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        code: input,
        seed: parseInt($("seed").value, 10) || 0,
        stages,
        declarations: opts.declarationCount,
        caves: opts.caveCount,
        stringRatio: opts.stringRatio,
        commentProbability: opts.commentProbability,
      }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || "server returned " + resp.status);
    return data.output;
  }

  /* ---------------------------------------------------------------- *
   * Pipeline execution — choreographed, one stage at a time          *
   * ---------------------------------------------------------------- */
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  let running = false;

  function applyStage(stage, js, rng, opts) {
    switch (stage) {
      case "base64": return O.jsToBase64Wrapper(js);
      case "chunks": return O.obfuscateEncodedJs(O.jsToBase64(js), rng);
      case "varsplit": return O.splitChunkVariables(js, rng);
      case "strings": return O.escapeStrings(js, opts.stringRatio, rng);
      case "comments": return O.addRandomComments(js, opts.commentProbability, rng);
      case "declarations": return O.injectRandomDeclarations(js, opts.declarationCount, rng);
      case "deadcode": return O.injectCodeCaves(js, opts.caveCount, rng, corpus);
      default: throw new Error("unknown stage: " + stage);
    }
  }

  $("run-btn").addEventListener("click", async () => {
    if (running) return;
    const input = $("input").value;
    if (!input.trim()) {
      setVerdict("> error: input buffer is empty_", "fail");
      return;
    }
    running = true;
    $("run-btn").disabled = true;
    $("test-btn").disabled = true;
    setVerdict("> executing...", "");

    const opts = {
      stringRatio: parseFloat($("string-ratio").value),
      commentProbability: parseFloat($("comment-prob").value),
      declarationCount: parseInt($("declarations").value, 10) || 0,
      caveCount: parseInt($("caves").value, 10) || 0,
    };
    const stages = selectedStages();
    const rng = new O.Rng(parseInt($("seed").value, 10) || 0);

    let js = input;
    try {
      if (engine === "server") {
        // one request; the marker sweep plays while the server works
        const work = runOnServer(input, opts, stages);
        for (const stage of stages) {
          const row = stageEls.get(stage);
          row.classList.add("active");
          $("pipeline-status").innerHTML = "server <b>" + stage + "</b>";
          await sleep(70);
          row.classList.remove("active");
        }
        js = await work;
      } else {
        for (const stage of stages) {
          const row = stageEls.get(stage);
          row.classList.add("active");
          $("pipeline-status").innerHTML = "running <b>" + stage + "</b>";
          await sleep(90); // let the marker breathe before the swap
          js = applyStage(stage, js, rng, opts);
          row.classList.remove("active");
          await sleep(40);
        }
      }
      $("output").value = js;
      $("output").dispatchEvent(new Event("input"));
      updateStats(input, js);
      $("pipeline-status").innerHTML = "done <b>" + fmtBytes(byteLen(js)) + "</b>";
      setVerdict("> pipeline complete. run verify to prove equivalence_", "");
      $("test-btn").disabled = false;
    } catch (err) {
      setVerdict("> fault: " + err.message, "fail");
      $("pipeline-status").textContent = "fault";
    } finally {
      running = false;
      $("run-btn").disabled = false;
    }
  });

  /* ---------------------------------------------------------------- *
   * Sandbox verification: run original + obfuscated in isolated      *
   * iframes, capture console output, compare.                        *
   * ---------------------------------------------------------------- */
  function runInSandbox(code) {
    return new Promise((resolve) => {
      const iframe = document.createElement("iframe");
      iframe.setAttribute("sandbox", "allow-scripts");
      iframe.style.display = "none";
      const token = Math.random().toString(36).slice(2);
      const timer = setTimeout(() => cleanup(resolve({ error: "timeout" })), 5000);

      function onMsg(e) {
        if (!e.data || e.data.token !== token) return;
        window.removeEventListener("message", onMsg);
        cleanup(resolve(e.data));
      }
      function cleanup(done) {
        clearTimeout(timer);
        iframe.remove();
        done();
      }
      window.addEventListener("message", onMsg);
      iframe.srcdoc =
        "<script>(function(){var logs=[];console.log=function(){logs.push([].join.call(arguments,' '));};" +
        "try{new Function(" + JSON.stringify(code) + ")();" +
        "parent.postMessage({token:" + JSON.stringify(token) + ",logs:logs},'*');}" +
        "catch(err){parent.postMessage({token:" + JSON.stringify(token) +
        ",logs:logs,error:String(err)},'*');}})();<\/script>";
      document.body.appendChild(iframe);
    });
  }

  function setVerdict(text, cls) {
    const v = $("verdict");
    v.textContent = text;
    v.className = cls;
  }

  $("test-btn").addEventListener("click", async () => {
    const original = $("input").value;
    const obfuscated = $("output").value;
    if (!obfuscated) return;
    setVerdict("> sandbox: executing original...", "");
    const a = await runInSandbox(original);
    setVerdict("> sandbox: executing obfuscated...", "");
    const b = await runInSandbox(obfuscated);
    if (a.error || b.error) {
      setVerdict(
        "> MISMATCH\n  original:   " + (a.error || "ok") + "\n  obfuscated: " + (b.error || "ok"),
        "fail"
      );
      return;
    }
    const same = JSON.stringify(a.logs) === JSON.stringify(b.logs);
    setVerdict(
      same
        ? "> OUTPUT IDENTICAL\n  " + (a.logs.length || 0) + " console line(s) match"
        : "> MISMATCH\n  original:   " + JSON.stringify(a.logs).slice(0, 80) +
          "\n  obfuscated: " + JSON.stringify(b.logs).slice(0, 80),
      same ? "pass" : "fail"
    );
    $("pipeline-status").textContent = same ? "verified" : "fault";
  });

  /* ---------------------------------------------------------------- *
   * Pane buttons                                                     *
   * ---------------------------------------------------------------- */
  $("sample-btn").addEventListener("click", () => {
    $("input").value = SAMPLE;
    $("input").dispatchEvent(new Event("input"));
    updateStats($("input").value, $("output").value);
    updatePos();
  });
  $("clear-btn").addEventListener("click", () => {
    $("input").value = "";
    $("input").dispatchEvent(new Event("input"));
  });
  $("copy-btn").addEventListener("click", () => {
    navigator.clipboard.writeText($("output").value).then(() => {
      $("pipeline-status").textContent = "copied";
    });
  });
  $("download-btn").addEventListener("click", () => {
    const blob = new Blob([$("output").value], { type: "text/javascript" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "obfuscated.js";
    a.click();
    URL.revokeObjectURL(a.href);
  });

  $("input").value = SAMPLE;
  $("input").dispatchEvent(new Event("input"));
  updateStats($("input").value, "");
  updatePos();
})();
