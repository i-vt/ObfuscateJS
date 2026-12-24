"""Unit tests for the parser-based stages added in 2.1."""
import random

import pytest

import FlattenControlFlow
import GlobalProxy
import JsLint
import JsTokenizer
import NumberObfuscate
import OpaqueWrap
import RenameIdentifiers
import StringArray
from conftest import node_check, node_run, requires_node

FN = """function add(a, b) {
  var sum = a + b;
  return sum;
}
console.log(add(2, 3));
"""


class TestTokenizer:
    def test_tokenizes_string_with_quotes_inside_regex(self):
        tokens = JsTokenizer.tokenize('var re = /["\']/;')
        kinds = [t.kind for t in tokens]
        assert "regex" in kinds

    def test_analyze_finds_function_decls_and_params(self):
        tokens, functions, root, refs = JsTokenizer.analyze(FN)
        assert len(functions) == 1
        assert functions[0].param_tokens == [("a", functions[0].param_tokens[0][1]),
                                              ("b", functions[0].param_tokens[1][1])]
        fn_scope = functions[0].scope
        assert "sum" in fn_scope.decls

    def test_analyze_unsupported_on_eval(self):
        with pytest.raises(JsTokenizer.Unsupported):
            JsTokenizer.analyze("var x = eval('1');")

    def test_analyze_unsupported_on_class(self):
        with pytest.raises(JsTokenizer.Unsupported):
            JsTokenizer.analyze("class A { }")

    def test_template_multiline_is_single_token(self):
        tokens = JsTokenizer.tokenize("var t = `a\nb ${x} c`;\n")
        tpls = [t for t in tokens if t.kind == "tpl"]
        assert len(tpls) == 1


class TestRename:
    def test_locals_renamed_consistently(self):
        out = RenameIdentifiers.rename_identifiers(FN, rng=random.Random(1))
        assert "sum" not in out
        assert "add" in out  # global function declaration stays reachable
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "5\n"

    def test_ternary_operand_renamed(self):
        code = "function f(n) { return n <= 1 ? n : n - 1; }\nconsole.log(f(5));\n"
        out = RenameIdentifiers.rename_identifiers(code, rng=random.Random(2))
        assert " n " not in out
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "4\n"

    def test_property_access_never_renamed(self):
        code = "var obj = { val: 7 };\nvar val = 1;\nconsole.log(obj.val, val);\n"
        out = RenameIdentifiers.rename_identifiers(code, rng=random.Random(3))
        assert "obj.val" in out  # property key untouched
        assert "obj._0x" not in out

    def test_param_default_referencing_outer_var(self):
        # regression: default-value idents must not be registered as params
        code = ("var base = 5;\n"
                "function g(a, b) { return a + b; }\n"
                "console.log(g(1), base);\n".replace("b) {", "b = base) {"))
        out = RenameIdentifiers.rename_identifiers(code, rng=random.Random(1))
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "6 5\n"

    def test_param_default_complex_expression(self):
        code = ("var o = 1;\n"
                "var f = function (a, b) { return a + b; };\n"
                "console.log(f(1), o);\n".replace("b) {", "b = (o + 1) * 2) {"))
        out = RenameIdentifiers.rename_identifiers(code, rng=random.Random(2))
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "5 1\n"

    def test_eval_file_untouched(self):
        code = "var x = eval('1'); console.log(x);"
        assert RenameIdentifiers.rename_identifiers(code, rng=random.Random(1)) == code

    def test_shadowed_names_get_distinct_names(self):
        code = ("var x = 1;\nfunction f() { var x = 2; return x; }\n"
                "console.log(x, f());\n")
        out = RenameIdentifiers.rename_identifiers(code, rng=random.Random(4))
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "1 2\n"


@requires_node
class TestRenameExecution:
    def test_renamed_output_identical(self):
        payload = ('function fib(n) { return n <= 1 ? n : fib(n - 1) + fib(n - 2); }\n'
                   "var t = 0; for (var i = 0; i < 8; i++) t += fib(i);\n"
                   'console.log("fib", t);\n')
        out = RenameIdentifiers.rename_identifiers(payload, rng=random.Random(5))
        assert node_check(out)
        rc, stdout, _ = node_run(out)
        assert rc == 0
        assert stdout == "fib 33\n"


class TestFlatten:
    def test_flattens_function_body(self):
        out = FlattenControlFlow.flatten_control_flow(FN, rng=random.Random(1))
        assert "switch" in out and "__st" in out
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "5\n"

    def test_multiple_returns(self):
        code = ("function g(n) {\n  if (n > 0) {\n    return \"pos\";\n  }\n"
                "  return \"neg\";\n}\nconsole.log(g(1), g(-1));\n")
        out = FlattenControlFlow.flatten_control_flow(code, rng=random.Random(2))
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "pos neg\n"

    def test_let_const_body_skipped(self):
        # regression: flattening lexical declarations into switch cases
        # changes their TDZ and breaks execution
        code = ("function f() {\n"
                "    var x = x;\n"
                "    let jam = JSON.stringify(x);\n"
                "    console.log((1 ? jam : 'alt'));\n"
                "}\n"
                "console.log(f());\n")
        out = FlattenControlFlow.flatten_control_flow(code, rng=random.Random(1))
        assert "switch" not in out
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "undefined\nundefined\n"

    def test_try_inside_body_skipped(self):
        code = ("function h() {\n  try { return 1; } catch (e) { return 2; }\n}\n"
                "console.log(h());\n")
        out = FlattenControlFlow.flatten_control_flow(code, rng=random.Random(3))
        assert "switch" not in out
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "1\n"

    def test_nested_function_expression_flattened(self):
        code = ("function outer() {\n  var x = 1;\n"
                "  var inner = function () { return x + 1; };\n  return inner();\n}\n"
                "console.log(outer());\n")
        out = FlattenControlFlow.flatten_control_flow(code, rng=random.Random(4))
        assert "switch" in out
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "2\n"


class TestNumbers:
    def test_integer_rewritten_and_equivalent(self):
        code = "var x = 42;\nconsole.log(x + 1);\n"
        out = NumberObfuscate.obfuscate_numbers(code, rng=random.Random(1))
        assert "42" not in out
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "43\n"

    def test_object_keys_untouched(self):
        code = "var o = { 42: 'answer' };\nconsole.log(o[42]);\n"
        out = NumberObfuscate.obfuscate_numbers(code, rng=random.Random(1))
        assert "{ 42: 'answer' }" in out
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "answer\n"


class TestStringArray:
    def test_strings_extracted_and_equivalent(self):
        code = 'console.log("hello world");\nconsole.log("hello world" + "!");\n'
        out = StringArray.obfuscate_strings_to_array(code, rng=random.Random(1))
        assert "_0xd" in out  # decoder call present
        assert 'console.log("hello world");' not in out  # literal usage replaced
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "hello world\nhello world!\n"

    def test_property_keys_untouched(self):
        code = 'var o = { "key": 1 };\nconsole.log(o["key"]);\n'
        out = StringArray.obfuscate_strings_to_array(code, rng=random.Random(1))
        assert '"key": 1' in out


class TestGlobalProxy:
    def test_console_aliased(self):
        code = 'console.log("hi");\nconsole.log("bye");\n'
        out = GlobalProxy.alias_globals(code, rng=random.Random(1))
        assert "console.log" not in out
        assert "= console;" in out
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "hi\nbye\n"

    def test_assigned_global_untouched(self):
        code = 'console = { log: function () {} };\nconsole.log("x");\n'
        out = GlobalProxy.alias_globals(code, rng=random.Random(1))
        assert out == code

    def test_use_strict_prologue_respected(self):
        code = '"use strict";\nvar local = 1;\nconsole.log(local);\n'
        out = GlobalProxy.alias_globals(code, rng=random.Random(1))
        assert out.startswith('"use strict";')
        first_decl = out.index("var _0g")
        assert first_decl > out.index('"use strict";')
        rc, stdout, _ = node_run(out)
        assert rc == 0


class TestOpaque:
    def test_wraps_and_preserves(self):
        code = ("function main() {\n  var a = 1;\n  console.log(a);\n}\nmain();\n")
        out = OpaqueWrap.wrap_opaque(code, probability=1.0, rng=random.Random(1))
        assert "if (" in out
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "1\n"

    def test_wraps_top_level_expressions(self):
        code = 'var a = 1;\nconsole.log(a);\n'
        out = OpaqueWrap.wrap_opaque(code, probability=1.0, rng=random.Random(1))
        assert "if (" in out
        rc, stdout, _ = node_run(out)
        assert rc == 0 and stdout == "1\n"

    def test_let_declaration_never_wrapped(self):
        code = 'let a = 1;\nconsole.log(a);\n'
        out = OpaqueWrap.wrap_opaque(code, probability=1.0, rng=random.Random(1))
        # the lexical declaration must stay at top level: wrapping it in a
        # block would change its scope
        assert "let a = 1;" in out
        assert "if (" not in out.split("let a = 1;")[0]


class TestLint:
    def test_shebang_warns(self):
        findings = JsLint.lint("#!/usr/bin/env node\nconsole.log(1);\n",
                               run_node_check=False)
        assert any(f["level"] == "warn" and "shebang" in f["message"]
                   for f in findings)

    def test_static_import_warns(self):
        findings = JsLint.lint("import x from 'y';\n", run_node_check=False)
        assert any("import" in f["message"] for f in findings)

    def test_eval_reports_stage_skip(self):
        findings = JsLint.lint("var x = eval('1');", run_node_check=False)
        assert any("skip" in f["message"] for f in findings)

    def test_clean_ascii_no_warnings(self):
        findings = JsLint.lint("console.log('ok');\n", run_node_check=False)
        assert not any(f["level"] == "warn" for f in findings)
