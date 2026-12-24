"""Unit tests for server.py - the zero-dependency web UI server."""
import json
import urllib.error
import urllib.request

import pytest

import server
from conftest import PROJECT_ROOT


def get(url):
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.status, resp.headers.get("Content-Type", ""), resp.read()


class TestCorpusHelpers:
    def test_corpus_files_finds_js(self):
        files = server.corpus_files()
        assert files and all(f.suffix == ".js" for f in files)

    def test_corpus_samples_respects_n(self):
        data = server.corpus_samples(n=5)
        assert len(data["snippets"]) == 5
        assert data["total"] >= 5

    def test_corpus_samples_missing_dir(self, tmp_path):
        data = server.corpus_samples(n=5, deadcode_dir=tmp_path / "nope")
        assert data == {"snippets": [], "total": 0}


class TestEndpoints:
    def test_health(self, http_server):
        status, ctype, body = get(http_server + "/api/health")
        assert status == 200
        data = json.loads(body)
        assert data["status"] == "ok"
        assert "selftest_ok" in data and "version" in data

    def test_corpus_endpoint(self, http_server):
        status, _, body = get(http_server + "/api/corpus?n=3")
        assert status == 200
        data = json.loads(body)
        assert len(data["snippets"]) == 3
        assert data["total"] > 0

    def test_corpus_bad_n_is_400_not_dropped(self, http_server):
        # used to raise ValueError and drop the connection with no response
        with pytest.raises(urllib.error.HTTPError) as exc:
            get(http_server + "/api/corpus?n=abc")
        assert exc.value.code == 400
        assert json.loads(exc.value.read())["error"]

    def test_obfuscate_bad_stage_order_is_400(self, http_server):
        # varsplit requires chunks; must be a clean 400, not a dropped conn
        req = urllib.request.Request(
            http_server + "/api/obfuscate",
            data=json.dumps({"code": "var x=1;", "stages": ["varsplit"]}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req, timeout=10)
        assert exc.value.code == 400
        assert "chunks" in json.loads(exc.value.read())["error"]

    def test_index_served(self, http_server):
        status, ctype, body = get(http_server + "/")
        assert status == 200
        assert "text/html" in ctype
        assert b"ObfuscateJS" in body

    def test_static_assets_served(self, http_server):
        for asset, ctype in [("/pipeline.js", "text/javascript"),
                             ("/manifest.webmanifest", "application/manifest+json"),
                             ("/sw.js", "text/javascript"),
                             ("/icon-192.png", "image/png")]:
            status, got_ctype, _ = get(http_server + asset)
            assert status == 200, asset
            assert ctype in got_ctype, asset

    def test_bundled_assets_served(self, http_server):
        # the React build emits hashed assets under /assets; index.html must
        # reference at least one script bundle that is actually served
        status, _, body = get(http_server + "/")
        assert status == 200
        import re
        match = re.search(r'(?:src|href)="(\./assets/[^"]+)"', body.decode("utf-8"))
        assert match, "index.html must reference a hashed asset"
        status, ctype, _ = get(http_server + "/" + match.group(1).removeprefix("./"))
        assert status == 200
        assert ctype.split(";")[0].strip() in ("text/javascript", "text/css")

    def test_path_traversal_blocked(self, http_server):
        with pytest.raises(urllib.error.HTTPError) as exc:
            get(http_server + "/../Dockerfile")
        assert exc.value.code == 404

    def test_missing_file_404(self, http_server):
        with pytest.raises(urllib.error.HTTPError) as exc:
            get(http_server + "/no-such-file.js")
        assert exc.value.code == 404
