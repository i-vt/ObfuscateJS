"""Unit tests for JsToBase64.py (stage 1)."""
import base64
import re
import subprocess
import sys

import pytest

import JsToBase64
from conftest import PROJECT_ROOT, node_run, requires_node


class TestWrapper:
    def test_output_format(self):
        out = JsToBase64.js_to_base64_wrapper('console.log("hi");')
        assert out.startswith('eval(decodeURIComponent(escape(atob("')
        assert out.endswith('"))));')

    def test_base64_roundtrip_ascii(self):
        code = 'var x = 1; console.log(x);'
        out = JsToBase64.js_to_base64_wrapper(code)
        payload = re.search(r'atob\("([A-Za-z0-9+/=]*)"\)', out).group(1)
        assert base64.b64decode(payload).decode("utf-8") == code

    def test_base64_roundtrip_unicode(self):
        code = 'console.log("héllo ✓ ünïcode");'
        payload = JsToBase64.js_to_base64(code)
        assert base64.b64decode(payload).decode("utf-8") == code

    def test_empty_code(self):
        assert JsToBase64.js_to_base64_wrapper("") == \
            'eval(decodeURIComponent(escape(atob(""))));'


@requires_node
class TestExecution:
    def test_wrapper_executes_original_code(self):
        code = 'console.log("base64 stage works");'
        wrapped = JsToBase64.js_to_base64_wrapper(code)
        rc, stdout, _ = node_run(wrapped)
        assert rc == 0
        assert stdout == "base64 stage works\n"

    def test_wrapper_executes_unicode_code(self):
        # atob() alone decodes to a Latin-1 byte string; the wrapper must
        # round-trip UTF-8 so non-ASCII payloads are not corrupted.
        code = 'console.log("héllo ✓ 中文 \U0001F600");'
        wrapped = JsToBase64.js_to_base64_wrapper(code)
        rc, stdout, _ = node_run(wrapped)
        assert rc == 0
        assert stdout == "héllo ✓ 中文 \U0001F600\n"


class TestCLI:
    def test_cli_code_flag(self):
        result = subprocess.run(
            [sys.executable, f"{PROJECT_ROOT}/JsToBase64.py", "--code", 'var a=1;'],
            capture_output=True, text=True,
        )
        assert result.returncode == 0
        assert result.stdout.strip().startswith('eval(decodeURIComponent(escape(atob("')

    def test_cli_missing_file_exits_nonzero(self):
        result = subprocess.run(
            [sys.executable, f"{PROJECT_ROOT}/JsToBase64.py", "--file", "/nonexistent.js"],
            capture_output=True, text=True,
        )
        assert result.returncode == 1
