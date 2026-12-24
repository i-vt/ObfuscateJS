#!/usr/bin/env node
/* Obfuscate a JS file through the ObfuscateJS API.
 *
 * Usage: node obfuscate_api.mjs payload.js [obfuscated.js] --seed 42 --preset light
 * Env:   OBF_BASE (default http://localhost:32552), OBF_API_KEY
 */
const BASE = (process.env.OBF_BASE || "http://localhost:32552").replace(/\/$/, "");
const API_KEY = process.env.OBF_API_KEY || "";

const args = process.argv.slice(2);
const [input, outputArg] = args.filter((a) => !a.startsWith("--"));
const opt = (name, dflt) => {
  const i = args.indexOf("--" + name);
  return i !== -1 ? args[i + 1] : dflt;
};

async function call(path, payload, retries = 3) {
  const resp = await fetch(BASE + path, {
    method: payload ? "POST" : "GET",
    headers: { "Content-Type": "application/json", ...(API_KEY ? { "X-API-Key": API_KEY } : {}) },
    body: payload ? JSON.stringify(payload) : undefined,
  });
  if (resp.status === 429 && retries > 0) {
    await new Promise((r) => setTimeout(r, (+(resp.headers.get("retry-after") || 1)) * 1000));
    return call(path, payload, retries - 1);
  }
  const data = await resp.json();
  if (!resp.ok) throw new Error(`HTTP ${resp.status}: ${JSON.stringify(data)}`);
  return data;
}

const health = await call("/api/health");
if (!health.selftest_ok) throw new Error("server self-test failed");
if (health.auth_enabled && !API_KEY) throw new Error("server requires OBF_API_KEY");

const fs = await import("node:fs");
const body = await call("/api/obfuscate", {
  code: fs.readFileSync(input, "utf8"),
  seed: opt("seed", null) === null ? null : Number(opt("seed")),
  preset: opt("preset", "light"),
  ...(opt("stages") ? { stages: opt("stages").split(",") } : {}),
});

const outPath = outputArg || input.replace(/\.js$/, "") + ".obf.js";
fs.writeFileSync(outPath, body.output);
console.log(`wrote ${outPath}: ${body.stats.inputBytes} -> ${body.stats.outputBytes} bytes (seed=${body.seed})`);
