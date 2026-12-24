/*
 * js_driver.js - run the browser pipeline port under Node for verification.
 * Usage: node js_driver.js <input.json> <output.txt>
 * input.json: { "code": "...", "options": { stages, seed, declarationCount, caveCount, stringRatio, commentProbability } }
 * Writes the obfuscated output to <output.txt> (UTF-8, no trailing newline added).
 */
"use strict";
const fs = require("fs");
const path = require("path");
const O = require(path.join(__dirname, "..", "..", "webui", "pipeline.js"));

const [inFile, outFile] = process.argv.slice(2);
const req = JSON.parse(fs.readFileSync(inFile, "utf-8"));
const res = O.runPipeline(req.code, req.options || {});
fs.writeFileSync(outFile, res.output);
