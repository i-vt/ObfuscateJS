"""Input linter: warn about payload characteristics before obfuscation.

Pure-python checks run everywhere; a syntax check via `node --check` is added
when a Node binary is available. Returns a list of {"level", "message"}
dicts; levels are "warn" or "info". Never raises on odd input.
"""
import re
import shutil
import subprocess
import tempfile
import os

from JsTokenizer import Unsupported, analyze

MAX_REASONABLE_LINE = 500


def lint(js_code, run_node_check=True):
    findings = []

    if js_code.startswith("#!"):
        findings.append({"level": "warn",
                         "message": "shebang line: the eval/Function wrapper "
                                    "does not support it and will throw"})

    if len(js_code) > 512 * 1024:
        findings.append({"level": "warn",
                         "message": "payload exceeds the 512 KB API limit; "
                                    "use the CLI for large inputs"})

    long_lines = [i + 1 for i, line in enumerate(js_code.split("\n"))
                  if len(line) > MAX_REASONABLE_LINE]
    if long_lines:
        findings.append({"level": "info",
                         "message": f"{len(long_lines)} line(s) over "
                                    f"{MAX_REASONABLE_LINE} chars (first at "
                                    f"line {long_lines[0]})"})

    if "</script" in js_code.lower():
        findings.append({"level": "info",
                         "message": "payload contains '</script': safe in the "
                                    "pipeline, and make_html neutralizes it"})

    try:
        tokens, _functions, _root, _refs = analyze(js_code)
    except Unsupported as exc:
        findings.append({"level": "info",
                         "message": f"tokenizer-restricted constructs present "
                                    f"({exc}): rename/flatten/proxy stages "
                                    f"will skip this payload"})
        return findings + _node_check(js_code, run_node_check)

    has = lambda kw: any(t.kind == "kw" and t.text == kw for t in tokens)
    ident = lambda name: any(t.kind == "ident" and t.text == name
                             for t in tokens)

    if has("import"):
        findings.append({"level": "warn",
                         "message": "static import found: the Function "
                                    "wrapper cannot execute modules"})
    if has("export"):
        findings.append({"level": "warn",
                         "message": "static export found: the Function "
                                    "wrapper cannot execute modules"})
    if ident("async"):
        findings.append({"level": "info",
                         "message": "async/await present: parser-based stages "
                                    "(rename, flatten, proxy, opaque) skip it"})
    if has("class"):
        findings.append({"level": "info",
                         "message": "class syntax present: parser-based "
                                    "stages skip it"})
    if has("debugger"):
        findings.append({"level": "info",
                         "message": "'debugger' statements will still trigger "
                                    "breakpoints after obfuscation"})

    non_ascii = sum(1 for ch in js_code if ord(ch) > 0x7F)
    if non_ascii:
        findings.append({"level": "info",
                         "message": f"{non_ascii} non-ASCII char(s): fully "
                                    f"supported by the UTF-8 wrapper"})

    return findings + _node_check(js_code, run_node_check)


def _node_check(js_code, enabled):
    if not enabled:
        return []
    node = shutil.which("node")
    if node is None:
        return []
    fd, path = tempfile.mkstemp(suffix=".js")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(js_code)
        r = subprocess.run([node, "--check", path], capture_output=True,
                           text=True, timeout=30)
        if r.returncode != 0:
            first = r.stderr.strip().splitlines()[0] if r.stderr.strip() else ""
            return [{"level": "warn",
                     "message": f"payload does not parse: {first}"}]
        return []
    except (OSError, subprocess.SubprocessError):
        return []
    finally:
        os.unlink(path)
