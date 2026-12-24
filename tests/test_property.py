"""Property-based tests for the line-boundary scanner (Hypothesis).

Skipped automatically when hypothesis is not installed.
"""
import random

import pytest

pytest.importorskip("hypothesis")

from hypothesis import HealthCheck, given, settings, strategies as st  # noqa: E402

import AddDeadCode  # noqa: E402
import AddRandomComments  # noqa: E402
import AddRandomDeclarations  # noqa: E402
import JsTokenizer  # noqa: E402
import jslineguard  # noqa: E402
from jslineguard import safe_boundaries  # noqa: E402

IDENT = st.sampled_from(["a", "bb", "ccc", "data", "x1"])
STR_CONTENT = st.sampled_from([
    "plain text", "with 'single'", 'with "double"', "uni é", "a b c",
])

program_fragments = st.recursive(
    st.one_of(
        st.builds(lambda i: f"var {i} = 1;", IDENT),
        st.builds(lambda i: f"{i} = {i} + 1;", IDENT),
        st.builds(lambda i: f"console.log({i});", IDENT),
        st.builds(lambda s: f"console.log({s});", STR_CONTENT),
        st.builds(lambda s: f"var t = {s};", STR_CONTENT),
    ),
    lambda children: st.one_of(
        st.builds(lambda parts: "\n".join(parts), st.lists(children, min_size=1, max_size=4)),
        st.builds(lambda c: f"function f() {{\n{c}\n}}", children),
        st.builds(lambda c: f"if (1) {{\n{c}\n}}", children),
    ),
    max_leaves=12,
)


@given(st.tuples(program_fragments, st.randoms()))
@settings(max_examples=60, deadline=None,
          suppress_health_check=list(HealthCheck))
def test_injection_at_safe_boundary_preserves_parse(pair):
    program, rnd = pair
    rng = random.Random(rnd.randint(0, 2**31))
    # the program itself must be plausible JS; skip ones our own tokenizer
    # cannot understand (they are rejected by the stages anyway)
    try:
        JsTokenizer.analyze(program)
    except JsTokenizer.Unsupported:
        return

    boundaries = safe_boundaries(program)
    assert boundaries, "at least one boundary must exist"
    point = rnd.choice(boundaries)
    lines = program.split("\n")
    injected = "\n".join(lines[:point] + ["var __marker_z = 1;"] + lines[point:])
    # the marker line must start in plain statement context: if the boundary
    # were inside a template/comment, the scanner would flag this line dirty
    assert jslineguard._scan(injected)[0][point] is True
    try:
        JsTokenizer.analyze(injected)
    except JsTokenizer.Unsupported:
        return


@given(st.tuples(program_fragments, st.randoms()))
@settings(max_examples=40, deadline=None,
          suppress_health_check=list(HealthCheck))
def test_line_stages_keep_bracket_balance(pair):
    program, rnd = pair
    rng = random.Random(rnd.randint(0, 2**31))
    try:
        JsTokenizer.analyze(program)
    except JsTokenizer.Unsupported:
        return
    variants = [
        AddRandomComments.add_random_comments_to_js(program, 0.4, rng),
        AddRandomDeclarations.inject_random_vars(program, 20, rng),
        AddDeadCode.inject_code_caves(program, 8, rng, js_files=[]),
    ]
    for out in variants:
        assert jslineguard.braces_balanced(out)
