"""Unit tests for the REST API (POST /api/obfuscate) and config loading."""
import json
import urllib.error
import urllib.request

import pytest

import obfuscate
import server
from conftest import node_run, requires_node

PAYLOAD = 'console.log("api test");\nvar x = 40 + 2;\nconsole.log("answer:", x);\n'


def post_json(url, payload):
    """POST JSON; returns (status, parsed_body). Raises nothing on 4xx."""
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


class TestLoadConfig:
    def test_defaults(self, tmp_path):
        cfg = server.load_config(config_path=tmp_path / "absent.ini", env={})
        assert cfg == {"host": "0.0.0.0", "port": 32552}

    def test_config_file_override(self, tmp_path):
        ini = tmp_path / "config.ini"
        ini.write_text("[server]\nport = 9999\nhost = 127.0.0.1\n")
        cfg = server.load_config(config_path=ini, env={})
        assert cfg == {"host": "127.0.0.1", "port": 9999}

    def test_env_beats_config_file(self, tmp_path):
        ini = tmp_path / "config.ini"
        ini.write_text("[server]\nport = 9999\n")
        cfg = server.load_config(config_path=ini, env={"OBFUSCATE_PORT": "7777"})
        assert cfg["port"] == 7777

    def test_project_default_config_is_32552(self):
        from conftest import PROJECT_ROOT
        import pathlib
        cfg = server.load_config(config_path=pathlib.Path(PROJECT_ROOT) / "config.ini", env={})
        assert cfg["port"] == 32552


class TestObfuscateApiFunction:
    def test_success_shape(self):
        result, error = server.obfuscate_api({"code": PAYLOAD, "seed": 42,
                                              "declarations": 20, "caves": 5})
        assert error is None
        assert result["seed"] == 42
        assert result["stats"]["inputBytes"] > 0
        assert result["stats"]["outputBytes"] > result["stats"]["inputBytes"]
        assert "console.log" not in result["output"]

    def test_deterministic_with_seed(self):
        a, _ = server.obfuscate_api({"code": PAYLOAD, "seed": 7,
                                     "declarations": 10, "caves": 3})
        b, _ = server.obfuscate_api({"code": PAYLOAD, "seed": 7,
                                     "declarations": 10, "caves": 3})
        assert a["output"] == b["output"]

    def test_stage_subset(self):
        result, error = server.obfuscate_api({"code": PAYLOAD, "stages": ["base64"]})
        assert error is None
        assert result["output"].startswith('eval(decodeURIComponent(escape(atob("')

    @pytest.mark.parametrize("payload,fragment", [
        ({}, "code"),
        ({"code": ""}, "non-empty"),
        ({"code": 123}, "code"),
        ({"code": PAYLOAD, "stages": ["bogus"]}, "unknown stage"),
        ({"code": PAYLOAD, "stages": "base64"}, "list"),
        ({"code": PAYLOAD, "seed": "42"}, "seed"),
        ({"code": PAYLOAD, "seed": True}, "seed"),
        ({"code": PAYLOAD, "declarations": "many"}, "declarations"),
        ({"code": PAYLOAD, "stringRatio": 2}, None),  # clamped, not an error
    ])
    def test_validation(self, payload, fragment):
        result, error = server.obfuscate_api(payload)
        if fragment is None:
            assert error is None
        else:
            assert result is None
            assert fragment in error

    def test_counts_are_clamped(self):
        result, error = server.obfuscate_api(
            {"code": PAYLOAD, "declarations": 10**9, "caves": -50,
             "seed": 1, "stages": ["base64", "declarations"]})
        assert error is None
        # clamped to MAX_DECLARATIONS rather than trying to allocate 1e9 vars
        assert result["output"].count("var ") <= server.MAX_DECLARATIONS + 5


@requires_node
class TestApiExecutionEquivalence:
    def test_api_output_runs_identically(self):
        result, error = server.obfuscate_api({"code": PAYLOAD, "seed": 42,
                                              "declarations": 50, "caves": 10})
        assert error is None
        rc, stdout, stderr = node_run(result["output"])
        assert rc == 0, stderr
        assert stdout == "api test\nanswer: 42\n"


class TestApiEndpoints:
    def test_post_obfuscate(self, http_server):
        status, body = post_json(http_server + "/api/obfuscate",
                                 {"code": PAYLOAD, "seed": 1,
                                  "declarations": 10, "caves": 3})
        assert status == 200
        assert body["output"]
        assert body["stats"]["outputBytes"] > body["stats"]["inputBytes"]

    def test_post_obfuscate_deterministic(self, http_server):
        req = {"code": PAYLOAD, "seed": 99, "declarations": 5, "caves": 2}
        _, a = post_json(http_server + "/api/obfuscate", req)
        _, b = post_json(http_server + "/api/obfuscate", req)
        assert a["output"] == b["output"]

    def test_post_obfuscate_bad_request(self, http_server):
        status, body = post_json(http_server + "/api/obfuscate", {"code": ""})
        assert status == 400
        assert "error" in body

    def test_post_obfuscate_invalid_json(self, http_server):
        req = urllib.request.Request(
            http_server + "/api/obfuscate", data=b"{not json",
            headers={"Content-Type": "application/json"}, method="POST")
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req, timeout=5)
        assert exc.value.code == 400

    def test_get_obfuscate_is_405(self, http_server):
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(http_server + "/api/obfuscate", timeout=5)
        assert exc.value.code == 405

    def test_post_unknown_route_is_404(self, http_server):
        status, body = post_json(http_server + "/api/nope", {"x": 1})
        assert status == 404

    def test_config_endpoint(self, http_server):
        with urllib.request.urlopen(http_server + "/api/config", timeout=5) as resp:
            body = json.loads(resp.read())
        assert body["port"] == 32552
        assert body["stages"] == obfuscate.STAGES
        assert body["corpus_total"] > 0
