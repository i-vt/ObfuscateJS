"""Unit tests for AddRandomComments.py (stage: comments)."""
import random

import AddRandomComments as comments
from conftest import node_check, requires_node

SAMPLE = """function add(a, b) {
    return a + b;
}
var x = add(1, 2);
console.log(x);
"""


class TestGenerateRandomWords:
    def test_returns_space_separated_words(self):
        text = comments.generate_random_words(rng=random.Random(1))
        assert text and "\n" not in text
        assert all(w.isalpha() for w in text.split())

    def test_deterministic_with_seed(self):
        a = comments.generate_random_words(rng=random.Random(1))
        b = comments.generate_random_words(rng=random.Random(1))
        assert a == b


class TestAddRandomComments:
    def test_original_lines_preserved_in_order(self):
        out = comments.add_random_comments_to_js(SAMPLE, probability=0.5, rng=random.Random(2))
        original_lines = SAMPLE.splitlines()
        it = iter(out.splitlines())
        for line in original_lines:
            assert any(next_line == line for next_line in it)

    def test_adds_comments(self):
        out = comments.add_random_comments_to_js(SAMPLE, probability=1.0, rng=random.Random(2))
        added = [l for l in out.splitlines() if l not in SAMPLE.splitlines()]
        assert added
        assert all(l.startswith("// ") for l in added)

    def test_function_always_gets_comment(self):
        out = comments.add_random_comments_to_js(SAMPLE, probability=0.0, rng=random.Random(2))
        lines = out.splitlines()
        idx = lines.index("function add(a, b) {")
        assert lines[idx - 1].startswith("// ")

    def test_probability_zero_only_comments_functions(self):
        out = comments.add_random_comments_to_js(SAMPLE, probability=0.0, rng=random.Random(5))
        assert len(out.splitlines()) == len(SAMPLE.splitlines()) + 1

    def test_deterministic_with_seed(self):
        a = comments.add_random_comments_to_js(SAMPLE, rng=random.Random(9))
        b = comments.add_random_comments_to_js(SAMPLE, rng=random.Random(9))
        assert a == b


@requires_node
def test_output_still_parses():
    out = comments.add_random_comments_to_js(SAMPLE, probability=1.0, rng=random.Random(3))
    assert node_check(out)


class TestTemplateLiteralSafety:
    TPL = 'var t = `line1\nline2`;\nconsole.log(JSON.stringify(t));\n'

    @requires_node
    def test_comments_do_not_alter_template(self):
        out = comments.add_random_comments_to_js(self.TPL, probability=1.0,
                                                 rng=random.Random(0))
        assert node_check(out)
        import subprocess
        from conftest import node_run
        _, stdout, _ = node_run(out)
        assert stdout == '"line1\\nline2"\n'
