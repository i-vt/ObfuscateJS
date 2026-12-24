"""End-to-end tests for obfuscate.py (unified pipeline runner)."""
import random

import pytest

import obfuscate
from conftest import node_check, node_run, requires_node

PAYLOAD = 'console.log("ObfuscateJS pipeline test 123");\nvar x = 40 + 2;\nconsole.log("answer:", x);\n'
EXPECTED_STDOUT = "ObfuscateJS pipeline test 123\nanswer: 42\n"


class TestRunPipeline:
    def test_unknown_stage_raises(self):
        with pytest.raises(ValueError, match="Unknown stage"):
            obfuscate.run_pipeline("var x = 1;", stages=["bogus"])

    def test_vsplit_requires_chunks(self):
        with pytest.raises(ValueError, match="requires stage 'chunks'"):
            obfuscate.run_pipeline("var x = 1;", stages=["varsplit"])

    def test_vsplit_after_chunks_ok(self, deadcode_dir):
        out = obfuscate.run_pipeline(PAYLOAD, stages=["chunks", "varsplit"],
                                     seed=1, deadcode_dir=deadcode_dir)
        assert "var" in out

    @requires_node
    def test_unicode_payload_executes_identically(self, deadcode_dir):
        payload = 'console.log("héllo 中文 \U0001F600");\n'
        obfuscated = obfuscate.run_pipeline(payload, seed=3, declaration_count=20,
                                            cave_count=3, deadcode_dir=deadcode_dir)
        rc, stdout, stderr = node_run(obfuscated)
        assert rc == 0, stderr
        assert stdout == "héllo 中文 \U0001F600\n"

    def test_deterministic_with_seed(self, deadcode_dir):
        a = obfuscate.run_pipeline(PAYLOAD, seed=42, declaration_count=20,
                                   cave_count=5, deadcode_dir=deadcode_dir)
        b = obfuscate.run_pipeline(PAYLOAD, seed=42, declaration_count=20,
                                   cave_count=5, deadcode_dir=deadcode_dir)
        assert a == b

    def test_different_seeds_differ(self, deadcode_dir):
        a = obfuscate.run_pipeline(PAYLOAD, seed=1, declaration_count=20,
                                   cave_count=5, deadcode_dir=deadcode_dir)
        b = obfuscate.run_pipeline(PAYLOAD, seed=2, declaration_count=20,
                                   cave_count=5, deadcode_dir=deadcode_dir)
        assert a != b

    def test_output_is_actually_obfuscated(self, deadcode_dir):
        out = obfuscate.run_pipeline(PAYLOAD, seed=42, declaration_count=20,
                                     cave_count=5, deadcode_dir=deadcode_dir)
        assert "console.log" not in out  # original identifiers no longer visible
        assert len(out) > len(PAYLOAD) * 10

    def test_stage_subset(self):
        out = obfuscate.run_pipeline(PAYLOAD, stages=["base64"], seed=1)
        assert out.startswith('eval(decodeURIComponent(escape(atob("')

    def test_skip_via_stage_filtering(self, deadcode_dir):
        stages = [s for s in obfuscate.STAGES if s not in ("comments", "deadcode")]
        out = obfuscate.run_pipeline(PAYLOAD, stages=stages, seed=42,
                                     declaration_count=10, deadcode_dir=deadcode_dir)
        assert "// " not in out  # no comments were added


@requires_node
class TestExecutionEquivalence:
    def test_full_pipeline_output_matches_original(self, deadcode_dir):
        obfuscated = obfuscate.run_pipeline(PAYLOAD, seed=42, declaration_count=50,
                                            cave_count=10, deadcode_dir=deadcode_dir)
        assert node_check(obfuscated)
        rc, stdout, stderr = node_run(obfuscated)
        assert rc == 0, stderr
        assert stdout == EXPECTED_STDOUT

    def test_pipeline_with_real_corpus(self):
        import os
        if not os.path.isdir("./deadcode"):
            pytest.skip("deadcode corpus not present")
        obfuscated = obfuscate.run_pipeline(PAYLOAD, seed=42, declaration_count=100,
                                            cave_count=20)
        assert node_check(obfuscated)
        rc, stdout, stderr = node_run(obfuscated)
        assert rc == 0, stderr
        assert stdout == EXPECTED_STDOUT
