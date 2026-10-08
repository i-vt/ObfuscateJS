"""Shared fixtures and Node.js helpers for the ObfuscateJS test suite."""
import os
import shutil
import subprocess
import sys
import tempfile

import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

NODE = shutil.which("node")

requires_node = pytest.mark.skipif(NODE is None, reason="node executable not found")


def node_run(code, timeout=30):
    """Execute JavaScript with Node. Returns (returncode, stdout, stderr)."""
    fd, path = tempfile.mkstemp(suffix=".js")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(code)
        result = subprocess.run(
            [NODE, path], capture_output=True, text=True, timeout=timeout
        )
        return result.returncode, result.stdout, result.stderr
    finally:
        os.unlink(path)


def node_check(code):
    """Syntax-check JavaScript with `node --check`. Returns True if valid."""
    fd, path = tempfile.mkstemp(suffix=".js")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(code)
        result = subprocess.run(
            [NODE, "--check", path], capture_output=True, text=True, timeout=30
        )
        return result.returncode == 0
    finally:
        os.unlink(path)


@pytest.fixture
def node():
    if NODE is None:
        pytest.skip("node executable not found")
    return NODE


@pytest.fixture
def http_server():
    """Run the real HTTP handler on an ephemeral port for one test."""
    import threading
    from http.server import ThreadingHTTPServer

    import server

    srv = ThreadingHTTPServer(("127.0.0.1", 0), server.ObfuscateHandler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    thread.join(timeout=5)


@pytest.fixture
def deadcode_dir(tmp_path):
    """A small, known-good deadcode corpus in a temp directory."""
    snippet = tmp_path / "snippet.js"
    snippet.write_text(
        "var helper = function (xs) {\n"
        "    return xs.reduce(function (a, b) { return a + b; }, 0);\n"
        "};\n"
        "var junk = helper([1, 2, 3]);\n"
    )
    return str(tmp_path)
