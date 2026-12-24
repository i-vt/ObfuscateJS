"""Unit tests for make_html.py."""
import subprocess
import sys

import pytest

import make_html
from conftest import PROJECT_ROOT

TEMPLATE = "<html><script>\n// ThisIsAPlaceholder438u24iu3riujas70983274028734\n</script></html>"


class TestBuildHtml:
    def test_placeholder_replaced(self):
        out = make_html.build_html(TEMPLATE, "console.log(1);")
        assert "console.log(1);" in out
        assert make_html.PLACEHOLDER not in out

    def test_missing_placeholder_raises(self):
        with pytest.raises(ValueError, match="Placeholder not found"):
            make_html.build_html("<html></html>", "x")

    def test_custom_placeholder(self):
        out = make_html.build_html("<!-- CODE -->", "var a = 1;", placeholder="<!-- CODE -->")
        assert out == "var a = 1;"

    def test_script_close_tag_is_neutralized(self):
        # a raw "</script>" inside the payload would end the script element
        # early in the generated page
        out = make_html.build_html(TEMPLATE, 'var s = "</script>";')
        assert "</script>" not in out.split("</script></html>")[0]
        assert "<\\/script" in out

    def test_script_close_tag_case_insensitive(self):
        out = make_html.build_html(TEMPLATE, 'var s = "</ScRiPt>";')
        # the matched prefix is replaced; the raw closing tag must be gone
        assert "</ScRiPt" not in out
        assert "<\\/script" in out


class TestCLI:
    def test_cli_embeds_script(self, tmp_path):
        template = tmp_path / "t.html"
        template.write_text(TEMPLATE)
        replacement = tmp_path / "r.js"
        replacement.write_text("console.log('embedded');")
        result = subprocess.run(
            [sys.executable, f"{PROJECT_ROOT}/make_html.py",
             "--template", str(template), "--replacement", str(replacement)],
            capture_output=True, text=True,
        )
        assert result.returncode == 0
        assert "console.log('embedded');" in result.stdout
