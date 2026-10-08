"""Unit tests for AtobToChunks.py (stage 2)."""
import random

import pytest

import AtobToChunks
from conftest import node_check, node_run, requires_node


class TestSplitBase64:
    @pytest.mark.parametrize("length", [0, 1, 3, 9, 10, 11, 25, 64, 200])
    def test_chunks_join_to_original(self, length):
        rng = random.Random(1234)
        s = "".join(rng.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=", k=length))
        chunks = AtobToChunks.split_base64(s, rng=rng)
        assert "".join(chunks) == s

    def test_chunk_size_bounds(self):
        rng = random.Random(7)
        s = "a" * 100
        chunks = AtobToChunks.split_base64(s, min_chunk=3, max_chunk=10, rng=rng)
        # All chunks except possibly the last are within [min, max].
        for chunk in chunks[:-1]:
            assert 3 <= len(chunk) <= 10
        assert 1 <= len(chunks[-1]) <= 10

    def test_short_string_single_chunk(self):
        assert AtobToChunks.split_base64("abc") == ["abc"]

    def test_deterministic_with_seed(self):
        s = "x" * 50
        a = AtobToChunks.split_base64(s, rng=random.Random(42))
        b = AtobToChunks.split_base64(s, rng=random.Random(42))
        assert a == b

    def test_custom_bounds(self):
        rng = random.Random(99)
        chunks = AtobToChunks.split_base64("z" * 40, min_chunk=1, max_chunk=4, rng=rng)
        assert "".join(chunks) == "z" * 40
        assert all(1 <= len(c) <= 4 for c in chunks)


class TestObfuscateEncodedJs:
    def test_output_is_iife_with_join(self):
        out = AtobToChunks.obfuscate_encoded_js("aGVsbG8=", rng=random.Random(1))
        assert out.startswith("(function() {")
        assert out.rstrip().endswith("})();")
        assert '.join("")' in out
        # atob accessed via hex escapes, not as a literal identifier
        assert "atob" not in out.replace("\\x61\\x74\\x6f\\x62", "")

    def test_deterministic_with_seed(self):
        a = AtobToChunks.obfuscate_encoded_js("aGVsbG8=", rng=random.Random(5))
        b = AtobToChunks.obfuscate_encoded_js("aGVsbG8=", rng=random.Random(5))
        assert a == b

    def test_different_seeds_differ(self):
        a = AtobToChunks.obfuscate_encoded_js("aGVsbG8=", rng=random.Random(1))
        b = AtobToChunks.obfuscate_encoded_js("aGVsbG8=", rng=random.Random(2))
        assert a != b


@requires_node
class TestExecution:
    def test_obfuscated_code_executes_payload(self):
        import base64
        payload = 'console.log("chunks stage works");'
        b64 = base64.b64encode(payload.encode()).decode()
        obfuscated = AtobToChunks.obfuscate_encoded_js(b64, rng=random.Random(10))
        assert node_check(obfuscated)
        rc, stdout, _ = node_run(obfuscated)
        assert rc == 0
        assert stdout == "chunks stage works\n"
