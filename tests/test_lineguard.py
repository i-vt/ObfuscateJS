"""Unit tests for jslineguard.py (line-boundary safety scanner)."""
import jslineguard as lg


class TestSafeBoundaries:
    def test_simple_statements_all_boundaries(self):
        code = "var a = 1;\nvar b = 2;\nconsole.log(a + b);\n"
        assert lg.safe_boundaries(code) == [0, 1, 2, 3, 4]

    def test_multiline_template_middle_lines_excluded(self):
        code = "var t = `one\ntwo\nthree`;\nconsole.log(t);\n"
        # boundary before lines 1 and 2 would land inside the template
        assert lg.safe_boundaries(code) == [0, 3, 4, 5]

    def test_template_expression_excluded(self):
        code = "var t = `a ${\n  1 + 2\n} b`;\nconsole.log(t);\n"
        assert lg.safe_boundaries(code) == [0, 3, 4, 5]

    def test_nested_templates(self):
        code = "var t = `o ${`i ${1}`} e`;\nconsole.log(t);\n"
        assert lg.safe_boundaries(code) == [0, 1, 2, 3]

    def test_block_comment_excluded(self):
        code = "var a = 1;\n/* start\nmiddle\nend */\nvar b = 2;\n"
        assert lg.safe_boundaries(code) == [0, 1, 5, 6]

    def test_line_comment_boundaries_kept(self):
        code = "var a = 1;\n// a comment\nvar b = 2;\n"
        assert lg.safe_boundaries(code) == [0, 1, 2, 3, 4]

    def test_string_line_continuation_excluded(self):
        code = 'var s = "one \\\ntwo";\nconsole.log(s);\n'
        assert lg.safe_boundaries(code) == [0, 2, 3, 4]

    def test_regex_with_quotes_not_a_string(self):
        code = "var re = /['\"]/;\nvar s = 'x';\n"
        # the quote inside the character class must not open a string state
        assert lg.safe_boundaries(code) == [0, 1, 2, 3]

    def test_unterminated_constructs_flagged(self):
        code = "var t = `one\ntwo\n"
        boundaries = lg.safe_boundaries(code)
        assert 1 not in boundaries and 2 not in boundaries

    def test_asi_hazard_line_starting_with_bracket(self):
        # 'var a = b\n[1,2]' parses as member access; injecting between
        # the lines would change the program
        code = "var a = b\n[1, 2].forEach(f);\n"
        assert lg.safe_boundaries(code) == [0, 2, 3]

    def test_empty_code(self):
        assert lg.safe_boundaries("") == [0, 1]


class TestBracesBalanced:
    def test_balanced(self):
        assert lg.braces_balanced("var o = { a: [1, (2)] };")

    def test_unbalanced(self):
        assert not lg.braces_balanced("var o = { a: 1;")

    def test_unbalanced_close_first(self):
        assert not lg.braces_balanced("var o = );")

    def test_brackets_in_strings_ignored(self):
        assert lg.braces_balanced('var s = "}}}(((";\nvar t = `}}${1}{{`;')

    def test_brackets_in_regex_ignored(self):
        assert lg.braces_balanced("var re = /[){}]/;\nvar ok = 1;")

    def test_brackets_in_comments_ignored(self):
        assert lg.braces_balanced("/* } } ( */var ok = 1;")
