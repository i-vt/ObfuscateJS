"""Unit tests for StringEscaper.py (new stage: string escaping)."""
import random
import re

import StringEscaper as esc
from conftest import node_run, requires_node

SAMPLE = 'var greeting = "Hello World 123";\nconsole.log(greeting);\n'


class TestEscapeStringContent:
    def test_output_contains_escapes(self):
        out = esc.escape_string_content("Hello World", rng=random.Random(1))
        assert re.search(r"\\x[0-9a-f]{2}|\\u[0-9a-f]{4}", out)

    def test_escapes_never_contain_raw_quotes_or_backslashes_beyond_escapes(self):
        out = esc.escape_string_content("test string!", rng=random.Random(2))
        assert '"' not in out
        # every backslash starts a valid \xHH or \uHHHH escape
        assert re.fullmatch(r"(\\x[0-9a-f]{2}|\\u[0-9a-f]{4}|[^\\])*", out)

    def test_deterministic_with_seed(self):
        a = esc.escape_string_content("abcdef", rng=random.Random(3))
        b = esc.escape_string_content("abcdef", rng=random.Random(3))
        assert a == b


class TestObfuscateStrings:
    def test_ratio_zero_leaves_code_unchanged(self):
        assert esc.obfuscate_strings(SAMPLE, ratio=0.0, rng=random.Random(1)) == SAMPLE

    def test_ratio_one_escapes_all_eligible_strings(self):
        out = esc.obfuscate_strings(SAMPLE, ratio=1.0, rng=random.Random(1))
        assert '"Hello World 123"' not in out
        assert "\\x" in out or "\\u" in out

    def test_strings_with_backslashes_untouched(self):
        code = 'var s = "already \\x41 escaped";'
        assert esc.obfuscate_strings(code, ratio=1.0, rng=random.Random(1)) == code

    def test_non_ascii_strings_untouched(self):
        # A \x escape reads exactly two hex digits in JS, so escaping any
        # char above U+00FF would corrupt it; such strings must be skipped.
        code = 'var s = "héllo 中文 \U0001F600";'
        assert esc.obfuscate_strings(code, ratio=1.0, rng=random.Random(1)) == code

    @requires_node
    def test_non_ascii_runtime_values_identical(self):
        original = 'console.log("héllo 中文 \U0001F600");'
        obfuscated = esc.obfuscate_strings(original, ratio=1.0, rng=random.Random(6))
        rc, stdout, _ = node_run(obfuscated)
        assert rc == 0
        assert stdout == "héllo 中文 \U0001F600\n"

    def test_single_quoted_strings_also_escaped(self):
        code = "var s = 'keep me';"
        out = esc.obfuscate_strings(code, ratio=1.0, rng=random.Random(1))
        assert "'keep me'" not in out
        assert out.startswith("var s = '") and out.endswith("';")  # quote style preserved

    @requires_node
    def test_string_values_identical_at_runtime(self):
        original = 'console.log("The quick brown fox 42!");'
        obfuscated = esc.obfuscate_strings(original, ratio=1.0, rng=random.Random(4))
        rc, stdout, _ = node_run(obfuscated)
        assert rc == 0
        assert stdout == "The quick brown fox 42!\n"

    @requires_node
    def test_single_quoted_values_identical_at_runtime(self):
        original = "console.log('single quoted value 7');"
        obfuscated = esc.obfuscate_strings(original, ratio=1.0, rng=random.Random(5))
        rc, stdout, _ = node_run(obfuscated)
        assert rc == 0
        assert stdout == "single quoted value 7\n"
