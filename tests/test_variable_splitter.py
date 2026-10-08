"""Unit tests for AtobChunkVariableSplitter.py (stage 3)."""
import base64
import random
import re

import pytest

import AtobChunkVariableSplitter as splitter
import AtobToChunks
from conftest import node_check, node_run, requires_node

SAMPLE = """(function() {
    var abcdef = ["aGVs","bG8g","d29y","bGQ="];
    var joined = abcdef.join("");
    var decoder = this["\\x61\\x74\\x6f\\x62"];
    var runner = Function;
    runner(decoder(joined))();
})();"""


class TestExtractArray:
    def test_extracts_var_name_and_items(self):
        var_name, items, span = splitter.extract_array(SAMPLE)
        assert var_name == "abcdef"
        assert items == ["aGVs", "bG8g", "d29y", "bGQ="]
        assert SAMPLE[span[0]:span[1]].startswith("var abcdef")

    def test_raises_on_missing_array(self):
        with pytest.raises(ValueError, match="AtobToChunks"):
            splitter.extract_array("var x = 1;")

    def test_no_eval_injection(self):
        # ast.literal_eval rejects anything that isn't a plain literal
        with pytest.raises(ValueError):
            splitter.extract_array('var x = [process.exit(1)];')


class TestGenerateRandomDict:
    def test_size_and_uniqueness(self):
        d = splitter.generate_random_dict(50, rng=random.Random(3))
        assert len(d) == 50
        assert len(set(d.values())) == 50  # all names unique

    def test_names_are_valid_identifiers(self):
        d = splitter.generate_random_dict(20, rng=random.Random(4))
        for name in d.values():
            assert re.fullmatch(r"[a-z]{5,15}", name)


class TestProcessJs:
    def test_original_array_replaced_by_variables(self):
        out = splitter.process_js(SAMPLE, rng=random.Random(8))
        assert '["aGVs"' not in out
        # each chunk is now its own var declaration
        for chunk in ["aGVs", "bG8g", "d29y", "bGQ="]:
            assert f"'{chunk}'" in out

    def test_deterministic_with_seed(self):
        a = splitter.process_js(SAMPLE, rng=random.Random(8))
        b = splitter.process_js(SAMPLE, rng=random.Random(8))
        assert a == b


@requires_node
class TestExecution:
    def test_split_code_behaves_identically(self):
        payload = 'console.log("splitter stage works");'
        b64 = base64.b64encode(payload.encode()).decode()
        chunked = AtobToChunks.obfuscate_encoded_js(b64, rng=random.Random(11))
        split = splitter.process_js(chunked, rng=random.Random(12))
        assert node_check(split)
        rc, stdout, _ = node_run(split)
        assert rc == 0
        assert stdout == "splitter stage works\n"
