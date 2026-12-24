"""Unit tests for AddDeadCode.py (stage: dead code caves)."""
import random

import AddDeadCode as dead
from conftest import node_check, node_run, requires_node

SAMPLE = """var a = 1;
var b = 2;
console.log(a + b);
"""


class TestFalseConditions:
    def test_count_and_format(self):
        conditions = dead.generate_false_js_conditions(count=25, rng=random.Random(1))
        assert len(conditions) == 25
        assert all(c.startswith("if (") for c in conditions)

    def test_conditions_are_unique(self):
        conditions = dead.generate_false_js_conditions(count=50, rng=random.Random(2))
        assert len(set(conditions)) == 50

    @requires_node
    def test_conditions_are_actually_false(self):
        conditions = dead.generate_false_js_conditions(count=100, rng=random.Random(3))
        code = "\n".join(f"{c} {{ console.log('EXECUTED'); }}" for c in conditions)
        rc, stdout, stderr = node_run(code)
        assert rc == 0, stderr
        assert stdout == ""  # no body ever ran


class TestCorpusLoading:
    def test_get_all_js_files(self, deadcode_dir):
        files = dead.get_all_js_files(deadcode_dir)
        assert len(files) == 1
        assert files[0].endswith("snippet.js")

    def test_get_random_js_reads_file(self, deadcode_dir):
        files = dead.get_all_js_files(deadcode_dir)
        content = dead.get_random_js(js_files=files, rng=random.Random(1))
        assert "helper" in content

    def test_fallback_when_corpus_empty(self, tmp_path):
        content = dead.get_random_js(js_files=[], rng=random.Random(1))
        assert content in dead.FALLBACK_SNIPPETS

    def test_fallback_when_corpus_missing(self):
        content = dead.get_random_js(
            js_files=dead.get_all_js_files("/nonexistent-dir"), rng=random.Random(1))
        assert content in dead.FALLBACK_SNIPPETS


class TestInjectCodeCaves:
    def test_adds_caves_and_keeps_original(self, deadcode_dir):
        files = dead.get_all_js_files(deadcode_dir)
        out = dead.inject_code_caves(SAMPLE, num_caves=5, rng=random.Random(5), js_files=files)
        assert out.count("if (") >= 5
        for line in SAMPLE.splitlines():
            assert line in out

    def test_cave_count_exceeds_line_count(self, deadcode_dir):
        # every requested cave is inserted, even when caves outnumber lines
        files = dead.get_all_js_files(deadcode_dir)
        out = dead.inject_code_caves(SAMPLE, num_caves=25, rng=random.Random(6), js_files=files)
        assert out.count("if (") >= 25

    def test_empty_input(self, deadcode_dir):
        assert dead.inject_code_caves("", num_caves=3, rng=random.Random(1)) == ""

    def test_deterministic_with_seed(self, deadcode_dir):
        files = dead.get_all_js_files(deadcode_dir)
        a = dead.inject_code_caves(SAMPLE, num_caves=4, rng=random.Random(7), js_files=files)
        b = dead.inject_code_caves(SAMPLE, num_caves=4, rng=random.Random(7), js_files=files)
        assert a == b

    @requires_node
    def test_output_parses_and_never_executes_caves(self, deadcode_dir):
        files = dead.get_all_js_files(deadcode_dir)
        out = dead.inject_code_caves(SAMPLE, num_caves=10, rng=random.Random(8), js_files=files)
        assert node_check(out)
        rc, stdout, _ = node_run(out)
        assert rc == 0
        assert stdout == "3\n"  # only the original console.log ran

    @requires_node
    def test_real_corpus_output_parses(self):
        files = dead.get_all_js_files("./deadcode")
        if not files:
            import pytest
            pytest.skip("deadcode corpus not present")
        out = dead.inject_code_caves(SAMPLE, num_caves=10, rng=random.Random(9), js_files=files)
        assert node_check(out)


class TestTemplateLiteralSafety:
    TPL = 'var t = `line1\nline2`;\nconsole.log(JSON.stringify(t));\n'

    @requires_node
    def test_caves_do_not_alter_template(self):
        out = dead.inject_code_caves(self.TPL, num_caves=15,
                                     rng=random.Random(0), js_files=[])
        assert node_check(out)
        from conftest import node_run
        _, stdout, _ = node_run(out)
        assert stdout == '"line1\\nline2"\n'
