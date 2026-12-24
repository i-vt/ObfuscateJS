"""Unit tests for AddRandomDeclarations.py (stage: declarations)."""
import random
import re

import AddRandomDeclarations as decl
from conftest import node_check, requires_node

SAMPLE = """var a = 1;
var b = 2;
console.log(a + b);
"""

VAR_RE = re.compile(r"^\s*var ([a-z]+) = '([A-Za-z]+)';$")


class TestGenerators:
    def test_random_name_length(self):
        name = decl.generate_random_name(rng=random.Random(1))
        assert 6 <= len(name) <= 12
        assert name.isalpha() and name.islower()

    def test_random_name_unique_when_tracking(self):
        rng = random.Random(1)
        used = set()
        names = {decl.generate_random_name(length=6, rng=rng, used=used) for _ in range(200)}
        assert len(names) == 200

    def test_random_var_format(self):
        var = decl.generate_random_var(rng=random.Random(1))
        assert VAR_RE.match(var)


class TestInjectRandomVars:
    def test_injects_requested_count(self):
        out = decl.inject_random_vars(SAMPLE, count=10, rng=random.Random(2))
        injected = [l for l in out.splitlines() if VAR_RE.match(l)]
        # SAMPLE has 2 existing vars with numeric values, so all matches are injected
        assert len(injected) == 10

    def test_injected_names_unique(self):
        out = decl.inject_random_vars(SAMPLE, count=50, rng=random.Random(2))
        names = VAR_RE.findall(out)
        assert len({n for n, _ in names}) == len(names)

    def test_original_lines_preserved_in_order(self):
        out = decl.inject_random_vars(SAMPLE, count=7, rng=random.Random(3))
        original_lines = SAMPLE.splitlines()
        it = iter(out.splitlines())
        for line in original_lines:
            assert any(next_line == line for next_line in it)

    def test_count_larger_than_line_count(self):
        # count is honored exactly even when it exceeds the number of lines
        out = decl.inject_random_vars("var x = 1;", count=100, rng=random.Random(4))
        injected = [l for l in out.splitlines() if VAR_RE.match(l)]
        assert len(injected) == 100

    def test_count_zero(self):
        assert decl.inject_random_vars(SAMPLE, count=0, rng=random.Random(4)) == SAMPLE

    def test_deterministic_with_seed(self):
        a = decl.inject_random_vars(SAMPLE, count=10, rng=random.Random(6))
        b = decl.inject_random_vars(SAMPLE, count=10, rng=random.Random(6))
        assert a == b


@requires_node
def test_output_still_parses():
    out = decl.inject_random_vars(SAMPLE, count=20, rng=random.Random(7))
    assert node_check(out)


class TestTemplateLiteralSafety:
    TPL = 'var t = `line1\nline2`;\nconsole.log(JSON.stringify(t));\n'

    @requires_node
    def test_declarations_do_not_alter_template(self):
        out = decl.inject_random_vars(self.TPL, count=30, rng=random.Random(0))
        assert node_check(out)
        from conftest import node_run
        _, stdout, _ = node_run(out)
        assert stdout == '"line1\\nline2"\n'
