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
        assert json.loads(body) == {"status": "ok"}

    def test_corpus_endpoint(self, http_server):
        status, _, body = get(http_server + "/api/corpus?n=3")
        assert status == 200
        data = json.loads(body)
        assert len(data["snippets"]) == 3
        assert data["total"] > 0

    def test_index_served(self, http_server):
        status, ctype, body = get(http_server + "/")
        assert status == 200
        assert "text/html" in ctype
        assert b"OBFUSCATEJS" in body

    def test_static_assets_served(self, http_server):
        for asset, ctype in [("/pipeline.js", "text/javascript"),
                             ("/style.css", "text/css"),
                             ("/app.js", "text/javascript")]:
            status, got_ctype, _ = get(http_server + asset)
            assert status == 200, asset
            assert ctype in got_ctype, asset

    def test_path_traversal_blocked(self, http_server):
        with pytest.raises(urllib.error.HTTPError) as exc:
            get(http_server + "/../Dockerfile")
        assert exc.value.code == 404

    def test_missing_file_404(self, http_server):
        with pytest.raises(urllib.error.HTTPError) as exc:
            get(http_server + "/no-such-file.js")
        assert exc.value.code == 404
