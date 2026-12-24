"""Tests for the 2.1 server features: auth, rate limiting, batch, jobs,
gzip, and the extended health endpoint."""
import gzip
import json
import time
import urllib.error
import urllib.request

import pytest

import server
from conftest import http_server  # noqa: F401


@pytest.fixture(autouse=True)
def _fresh_rate_bucket():
    """The limiter keeps module-level state; isolate it between tests."""
    server._buckets.clear()
    yield
    server._buckets.clear()


def post(url, payload, headers=None, timeout=60):
    data = json.dumps(payload).encode()
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def get(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers=headers or {}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


@pytest.fixture
def authed_server(http_server, monkeypatch):
    monkeypatch.setattr(server, "API_KEY", "test-key")
    yield http_server


@pytest.fixture
def limited_server(http_server, monkeypatch):
    monkeypatch.setattr(server, "RATE_LIMIT", 3.0)
    monkeypatch.setattr(server, "RATE_BURST", 2.0)
    server._buckets.clear()
    yield http_server


class TestAuth:
    def test_missing_key_rejected(self, authed_server):
        status, _, body = post(authed_server + "/api/obfuscate",
                               {"code": "var x = 1;"})
        assert status == 401
        assert "error" in json.loads(body)

    def test_wrong_key_rejected(self, authed_server):
        status, _, _ = post(authed_server + "/api/obfuscate",
                            {"code": "var x = 1;"}, {"X-API-Key": "nope"})
        assert status == 401

    def test_correct_key_accepted(self, authed_server):
        status, _, body = post(authed_server + "/api/obfuscate",
                               {"code": "var x = 1;"}, {"X-API-Key": "test-key"})
        assert status == 200
        assert json.loads(body)["output"]

    def test_get_endpoints_stay_open(self, authed_server):
        status, _, _ = get(authed_server + "/api/health")
        assert status == 200


class TestRateLimit:
    def test_third_request_gets_429(self, limited_server):
        ok = 0
        for _ in range(4):
            status, headers, body = post(limited_server + "/api/obfuscate",
                                         {"code": "var x = 1;"})
            if status == 200:
                ok += 1
            else:
                assert status == 429
                assert "Retry-After" in headers
                assert "error" in json.loads(body)
        assert ok == 2


class TestBatch:
    def test_batch_runs_each_item(self, http_server):
        payload = {"items": [
            {"name": "first", "code": "console.log('a');", "seed": 1},
            {"name": "broken"},
            {"name": "second", "code": "console.log('b');", "seed": 2},
        ]}
        status, _, body = post(http_server + "/api/obfuscate/batch", payload)
        assert status == 200
        results = json.loads(body)["results"]
        assert results[0]["name"] == "first" and results[0]["output"]
        assert "error" in results[1]
        assert results[2]["output"]

    def test_batch_item_cap(self, http_server):
        payload = {"items": [{"code": "var x=1;"}] * (server.MAX_BATCH_ITEMS + 1)}
        status, _, body = post(http_server + "/api/obfuscate/batch", payload)
        assert status == 400
        assert "max" in json.loads(body)["error"]


class TestJobs:
    def test_async_job_lifecycle(self, http_server):
        status, _, body = post(http_server + "/api/obfuscate",
                               {"code": "console.log('job');", "async": True,
                                "seed": 9})
        assert status == 202
        job_id = json.loads(body)["job_id"]

        result = None
        for _ in range(30):
            status, _, body = get(f"{http_server}/api/jobs/{job_id}")
            assert status == 200
            result = json.loads(body)
            if result["status"] in ("done", "failed"):
                break
            time.sleep(0.2)
        assert result["status"] == "done"
        assert result["result"]["output"]

    def test_unknown_job_404(self, http_server):
        status, _, _ = get(http_server + "/api/jobs/doesnotexist")
        assert status == 404

    def test_async_requires_code(self, http_server):
        status, _, body = post(http_server + "/api/obfuscate",
                               {"async": True})
        assert status == 400


class TestHealthAndCompression:
    def test_health_reports_selftest_and_version(self, http_server):
        status, _, body = get(http_server + "/api/health")
        assert status == 200
        data = json.loads(body)
        assert data["selftest_ok"] is True
        assert data["version"] == server.APP_VERSION
        assert data["uptime_s"] >= 0

    def test_gzip_when_accepted(self, http_server):
        code = "var x = 1; console.log(x + " + "1, ".join("2" for _ in range(300)) + "2);"
        status, headers, body = post(http_server + "/api/obfuscate",
                                     {"code": code, "seed": 1},
                                     {"Accept-Encoding": "gzip"})
        assert status == 200
        assert headers.get("Content-Encoding") == "gzip"
        decompressed = gzip.decompress(body)
        assert json.loads(decompressed)["output"]

    def test_openapi_spec_served(self, http_server):
        status, _, body = get(http_server + "/openapi.json")
        assert status == 200
        spec = json.loads(body)
        assert spec["openapi"] == "3.0.3"
        assert "/api/obfuscate/batch" in spec["paths"]


class TestPreset:
    def test_light_preset_produces_small_output(self, http_server):
        code = "console.log('preset test');"
        _, _, default_body = post(http_server + "/api/obfuscate",
                                  {"code": code, "seed": 1})
        _, _, light_body = post(http_server + "/api/obfuscate",
                                {"code": code, "seed": 1, "preset": "light"})
        default_bytes = json.loads(default_body)["stats"]["outputBytes"]
        light_bytes = json.loads(light_body)["stats"]["outputBytes"]
        assert light_bytes < default_bytes // 5, \
            f"light ({light_bytes}B) should be much smaller than default ({default_bytes}B)"

    def test_light_preset_matches_explicit_bundle(self, http_server):
        # preset light must equal the explicit documented stage/parameter
        # bundle, byte for byte with a fixed seed
        code = "var localName = 1; console.log(localName);"
        _, _, a = post(http_server + "/api/obfuscate",
                       {"code": code, "seed": 1, "preset": "light"})
        _, _, b = post(http_server + "/api/obfuscate",
                       {"code": code, "seed": 1,
                        "stages": ["base64", "chunks", "varsplit", "strings"],
                        "declarations": 50, "caves": 10,
                        "stringRatio": 0.8, "commentProbability": 0.15})
        assert json.loads(a)["output"] == json.loads(b)["output"]

    def test_explicit_fields_override_preset(self, http_server):
        code = "var q = 1;" * 10
        _, _, full = post(http_server + "/api/obfuscate",
                          {"code": code, "seed": 1, "preset": "heavy"})
        _, _, small = post(http_server + "/api/obfuscate",
                           {"code": code, "seed": 1, "preset": "heavy",
                            "declarations": 3, "caves": 2})
        full_b = json.loads(full)["stats"]["outputBytes"]
        small_b = json.loads(small)["stats"]["outputBytes"]
        assert 0 < small_b < full_b // 3

    def test_invalid_preset_rejected(self, http_server):
        status, _, body = post(http_server + "/api/obfuscate",
                               {"code": "var q = 1;", "preset": "paranoid"})
        assert status == 400
        assert "preset" in json.loads(body)["error"]

    def test_preset_works_in_batch_items(self, http_server):
        status, _, body = post(http_server + "/api/obfuscate/batch",
                               {"items": [{"code": "console.log('a');",
                                           "seed": 1, "preset": "light"}]})
        assert status == 200
        results = json.loads(body)["results"]
        assert results[0]["output"]


class TestCors:
    def test_preflight_options(self, http_server):
        req = urllib.request.Request(http_server + "/api/obfuscate",
                                     method="OPTIONS",
                                     headers={"Origin": "https://agent.example",
                                              "Access-Control-Request-Method": "POST",
                                              "Access-Control-Request-Headers": "content-type,x-api-key"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            assert resp.status == 204
            assert resp.headers["Access-Control-Allow-Origin"] == "*"
            assert "POST" in resp.headers["Access-Control-Allow-Methods"]
            assert "x-api-key" in resp.headers["Access-Control-Allow-Headers"].lower()

    def test_api_responses_carry_acao(self, http_server):
        req = urllib.request.Request(http_server + "/api/health",
                                     headers={"Origin": "https://agent.example"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            assert resp.headers["Access-Control-Allow-Origin"] == "*"


class TestConnectionHygiene:
    def test_oversized_body_closes_connection(self, http_server):
        # an unread oversized body must not poison the next keep-alive request
        import socket
        host, port = http_server.split("//")[1].split(":")
        sock = socket.create_connection((host, int(port)), timeout=10)
        body = b"x" * (server.MAX_BODY_BYTES + 1)
        try:
            try:
                sock.sendall(b"POST /api/obfuscate HTTP/1.1\r\n"
                             b"Host: x\r\nContent-Type: application/json\r\n"
                             b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body)
            except OSError:
                pass  # the server may close before the 2 MB body finishes sending
            # collect the whole response up to end-of-stream
            response = b""
            sock.settimeout(5)
            try:
                while True:
                    chunk = sock.recv(65536)
                    if not chunk:
                        break
                    response += chunk
            except OSError:
                pass
            assert b"400" in response.split(b"\r\n")[0]
            # a second request on this connection must be impossible
            try:
                sock.sendall(b"GET /api/health HTTP/1.1\r\nHost: x\r\n\r\n")
                follow = sock.recv(65536)
            except OSError:
                follow = b""
            assert follow == b"", "connection must close after an unread body"
        finally:
            sock.close()


class TestRateBucketSweep:
    def test_stale_clients_are_swept(self, monkeypatch):
        monkeypatch.setattr(server, "RATE_LIMIT", 10.0)
        monkeypatch.setattr(server, "RATE_BURST", 5.0)
        fake_time = [1000.0]
        monkeypatch.setattr(time, "monotonic", lambda: fake_time[0])
        server._buckets.clear()
        monkeypatch.setattr(server, "_bucket_last_sweep", fake_time[0])
        for i in range(5):
            assert server._rate_allow(f"10.0.0.{i}") == 0.0
        assert len(server._buckets) == 5
        # advance past the sweep interval: everyone goes stale
        fake_time[0] += server._BUCKET_SWEEP_INTERVAL + 1
        server._rate_allow("10.0.0.99")
        live = [c for c in server._buckets if c != "10.0.0.99"]
        assert live == [], f"stale buckets must be swept, got {live}"
        server._buckets.clear()


class TestConfigValidation:
    def test_invalid_port_rejected(self, tmp_path):
        bad = tmp_path / "config.ini"
        bad.write_text("[server]\nport = 99999\n")
        with pytest.raises(ValueError, match="port"):
            server.load_config(bad, env={})

    def test_valid_config_passes(self, tmp_path):
        good = tmp_path / "config.ini"
        good.write_text("[server]\nport = 40000\nhost = 127.0.0.1\n")
        cfg = server.load_config(good, env={})
        assert cfg["port"] == 40000
