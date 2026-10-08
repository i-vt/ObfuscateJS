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
