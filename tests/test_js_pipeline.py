"""Tests for webui/pipeline.js - the browser port of the obfuscation pipeline.

Each test writes a small Node script that requires pipeline.js, asserts inside
Node (so failures surface as non-zero exit codes), and prints a result line.
"""
import json
import os
import subprocess

import pytest
from conftest import PROJECT_ROOT, requires_node

PIPELINE_JS = os.path.join(PROJECT_ROOT, "webui", "pipeline.js")


def run_node_script(script, timeout=30):
    """Run a Node script with pipeline.js loaded. Returns CompletedProcess."""
    prelude = f'const O = require({json.dumps(PIPELINE_JS)});\n'
    return subprocess.run(
        ["node", "-e", prelude + script],
        capture_output=True, text=True, timeout=timeout,
    )


def assert_node_ok(script):
    result = run_node_script(script)
    assert result.returncode == 0, f"node failed:\n{result.stderr}"
    return result.stdout


@requires_node
class TestBase64Stage:
    def test_wrapper_format_and_roundtrip(self):
        assert_node_ok(r"""
            const code = 'console.log("héllo ✓");';
            const wrapped = O.jsToBase64Wrapper(code);
            if (!wrapped.startsWith('eval(decodeURIComponent(escape(atob("') || !wrapped.endsWith('"))));'))
                throw new Error('bad wrapper format');
            const payload = wrapped.match(/atob\("([A-Za-z0-9+/=]*)"\)/)[1];
            if (Buffer.from(payload, 'base64').toString('utf-8') !== code)
                throw new Error('base64 roundtrip failed');
        """)

    def test_b64encode_unicode_safe(self):
        assert_node_ok(r"""
            const s = '✓ ünïcode π';
            if (Buffer.from(O.b64encode(s), 'base64').toString('utf-8') !== s)
                throw new Error('unicode encode failed');
        """)


@requires_node
class TestChunkStage:
    def test_split_joins_back(self):
        assert_node_ok(r"""
            const rng = new O.Rng(1);
            const s = 'A'.repeat(137);
            const chunks = O.splitBase64(s, 3, 10, rng);
            if (chunks.join('') !== s) throw new Error('join mismatch');
            for (const c of chunks.slice(0, -1))
                if (c.length < 3 || c.length > 10) throw new Error('chunk out of bounds');
        """)

    def test_seeded_rng_is_deterministic(self):
        assert_node_ok(r"""
            const a = O.obfuscateEncodedJs('aGVsbG8=', new O.Rng(42));
            const b = O.obfuscateEncodedJs('aGVsbG8=', new O.Rng(42));
            const c = O.obfuscateEncodedJs('aGVsbG8=', new O.Rng(43));
            if (a !== b) throw new Error('same seed produced different output');
            if (a === c) throw new Error('different seeds produced same output');
        """)


@requires_node
class TestFalseConditions:
    def test_all_generated_conditions_are_false(self):
        out = assert_node_ok(r"""
            const rng = new O.Rng(3);
            for (let i = 0; i < 200; i++) {
                const cond = O.falseCondition(rng).slice(4, -1); // strip "if (" and ")"
                if (new Function('return (' + cond + ');')())
                    throw new Error('condition evaluated true: ' + cond);
            }
            console.log('all false');
        """)
        assert "all false" in out


@requires_node
class TestRunPipeline:
    PAYLOAD = 'console.log("JS pipeline test");\\nvar x = 40 + 2;\\nconsole.log("answer:", x);'

    def test_deterministic_and_obfuscated(self):
        assert_node_ok(r"""
            const payload = 'console.log("x");';
            const opts = { seed: 42, declarationCount: 50, caveCount: 10 };
            const a = O.runPipeline(payload, opts);
            const b = O.runPipeline(payload, opts);
            if (a.output !== b.output) throw new Error('non-deterministic');
            if (a.output.includes('console.log')) throw new Error('payload still visible');
            if (a.stats.length !== O.STAGES.length) throw new Error('missing stage stats');
        """)

    def test_unknown_stage_raises(self):
        assert_node_ok(r"""
            try { O.runPipeline('x', { stages: ['bogus'] }); throw new Error('no raise'); }
            catch (e) { if (!/Unknown stage/.test(e.message)) throw e; }
        """)

    def test_vsplit_requires_chunks(self):
        assert_node_ok(r"""
            try { O.runPipeline('var x=1;', { stages: ['varsplit'] }); throw new Error('no raise'); }
            catch (e) { if (!/requires stage 'chunks'/.test(e.message)) throw e; }
        """)

    def test_execution_equivalence(self):
        # Full pipeline, then execute the result in this same Node process and
        # capture console.log output for comparison.
        out = assert_node_ok(r"""
            const payload = 'console.log("JS pipeline test");\nvar x = 40 + 2;\nconsole.log("answer:", x);';
            const { output } = O.runPipeline(payload, {
                seed: 42, declarationCount: 100, caveCount: 20,
            });
            const logs = [];
            const orig = console.log;
            console.log = (...args) => logs.push(args.join(' '));
            new Function(output)();
            console.log = orig;
            orig(logs.join('\n'));
        """)
        assert out == "JS pipeline test\nanswer: 42\n"

    def test_execution_equivalence_unicode(self):
        # the UTF-8 escape/decode round trip must keep non-ASCII payloads intact
        out = assert_node_ok(r"""
            const payload = 'console.log("héllo \u{4e2d}\u{6587} \u{1F600}");';
            const { output } = O.runPipeline(payload, {
                seed: 42, declarationCount: 30, caveCount: 5,
            });
            const logs = [];
            const orig = console.log;
            console.log = (...args) => logs.push(args.join(' '));
            new Function(output)();
            console.log = orig;
            orig(logs.join('\n'));
        """)
        assert out == "héllo 中文 \U0001F600\n"

    def test_execution_equivalence_with_real_corpus(self):
        if not os.path.isdir(os.path.join(PROJECT_ROOT, "deadcode")):
            pytest.skip("deadcode corpus not present")
        assert_node_ok(r"""
            const fs = require('fs');
            const path = require('path');
            const dir = '""" + os.path.join(PROJECT_ROOT, "deadcode").replace("\\", "/") + r"""';
            const corpus = [];
            (function walk(d) {
                for (const f of fs.readdirSync(d)) {
                    const p = path.join(d, f);
                    if (fs.statSync(p).isDirectory()) walk(p);
                    else if (f.endsWith('.js')) corpus.push(fs.readFileSync(p, 'utf-8'));
                }
            })(dir);
            if (!corpus.length) throw new Error('corpus empty');
            const payload = 'console.log("corpus run", 6 * 7);';
            const { output } = O.runPipeline(payload, {
                seed: 7, declarationCount: 200, caveCount: 40, corpus,
            });
            const logs = [];
            const orig = console.log;
            console.log = (...args) => logs.push(args.join(' '));
            new Function(output)();
            console.log = orig;
            orig(logs.join('\n'));
        """) == "corpus run 42\n"


@requires_node
class TestEntropy:
    def test_shannon_entropy_values(self):
        assert_node_ok(r"""
            const approx = (a, b) => Math.abs(a - b) < 1e-9;
            if (O.shannonEntropy('') !== 0) throw new Error('empty');
            if (O.shannonEntropy('aaaa') !== 0) throw new Error('uniform');
            if (!approx(O.shannonEntropy('aab'.repeat(300)), 0.9182958340544896))
                throw new Error('known value mismatch');
        """)
