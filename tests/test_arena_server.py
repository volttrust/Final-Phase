"""The live Arena server for the 3D twin (scripts/arena_server.py)."""
import importlib.util
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
_spec = importlib.util.spec_from_file_location("arena_server", ROOT / "scripts/arena_server.py")
server = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(server)


class FakeLive:
    """Answers like server.LiveArena without loading a year."""
    neighborhood = "n1"
    attacks = ["bias_voltage", "stuck"]

    def __init__(self, ready=True, error=None, testable=True):
        self.ready, self.error, self.testable = ready, error, testable
        self.calls = []

    def inject(self, meter, attack):
        self.calls.append((meter, attack))
        if not self.testable:
            raise server.NotTestable(f"{meter} has no quiet moment for {attack}")
        return {"meta": {"meter": meter, "attack": attack, "recorded": False}}


def _inject(live, body):
    return server.respond(live, "POST", "/live/inject", json.dumps(body).encode())


def test_status_says_whether_live_attacks_are_ready():
    assert server.respond(FakeLive(ready=False), "GET", "/live/status", b"") == (
        200, {"ready": False, "error": None, "neighborhood": "n1", "attacks": ["bias_voltage", "stuck"]})
    status, body = server.respond(FakeLive(ready=False, error="missing file"), "GET", "/live/status", b"")
    assert (status, body["ready"], body["error"]) == (200, False, "missing file")


def test_inject_returns_the_live_run():
    live = FakeLive()
    status, body = _inject(live, {"neighborhood": "n1", "meter": "M001", "attack": "stuck"})
    assert (status, body["meta"]["recorded"], live.calls) == (200, False, [("M001", "stuck")])


@pytest.mark.parametrize("live, body, status", [
    (FakeLive(ready=False), {"neighborhood": "n1", "meter": "M001", "attack": "stuck"}, 503),
    (FakeLive(error="missing file"), {"neighborhood": "n1", "meter": "M001", "attack": "stuck"}, 503),
    (FakeLive(), {"neighborhood": "n2", "meter": "M001", "attack": "stuck"}, 404),
    (FakeLive(), {"neighborhood": "n1", "meter": "M001", "attack": "tap_swell"}, 422),
    (FakeLive(), {"neighborhood": "n1", "attack": "stuck"}, 400),
    (FakeLive(testable=False), {"neighborhood": "n1", "meter": "M001", "attack": "stuck"}, 409),
])
def test_inject_refuses_with_a_reason(live, body, status):
    got, payload = _inject(live, body)
    assert got == status and payload["error"]
    assert live.calls == ([("M001", "stuck")] if status == 409 else [])


def test_bad_json_and_unknown_paths():
    assert server.respond(FakeLive(), "POST", "/live/inject", b"{not json")[0] == 400
    assert server.respond(FakeLive(), "GET", "/nothing", b"")[0] == 404
    assert server.respond(FakeLive(), "GET", "/live/inject", b"")[0] == 404


def test_the_root_points_a_browser_to_the_twin():
    status, body = server.respond(FakeLive(), "GET", "/", b"")
    assert status == 200 and body["open_the_twin"] == "http://localhost:5173"


def test_serves_over_http_on_localhost():
    httpd = server.make_server(FakeLive(), port=0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}/live/"
    try:
        status = json.loads(urllib.request.urlopen(base + "status", timeout=5).read())
        assert status["ready"] is True
        req = urllib.request.Request(base + "inject", method="POST", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"neighborhood": "n1", "meter": "M002",
                                                      "attack": "tap_swell"}).encode())
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(req, timeout=5)
        assert err.value.code == 422 and json.loads(err.value.read())["error"]
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_without_true_values_live_attacks_stay_off(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    live = server.LiveArena(data)
    live.load()
    assert not live.ready and "meters_true.parquet" in live.error


@pytest.mark.slow
@pytest.mark.skipif(not (ROOT / "data/meters_true.parquet").exists(),
                    reason="the run's true series reads the git-ignored data/meters_true.parquet")
def test_a_live_run_has_the_recorded_run_shape(sim_data_dir):
    live = server.LiveArena(sim_data_dir)
    live.load()
    assert live.ready, live.error
    doc = live.inject("M001", "stuck")
    recorded = json.loads((ROOT / "web/public/fixtures/runs/n1/blind_fake_outage_alarm.json").read_text())
    assert set(doc) == set(recorded) and set(doc["meta"]) == set(recorded["meta"])
    assert (doc["meta"]["meter"], doc["meta"]["attack"], doc["meta"]["recorded"]) == ("M001", "stuck", False)
    assert doc["true_series"]["t"] == doc["reported_series"]["t"]
    json.dumps(doc, allow_nan=False)


def test_ops_paths_go_to_the_operator_desk(monkeypatch):
    seen = []

    def fake(desks, method, path, body):
        seen.append((desks, method, path))
        return 200, {"ok": True}

    monkeypatch.setattr(server.ops, "respond", fake)
    desks = object()
    assert server.respond(FakeLive(), "GET", "/ops/status", b"", desks) == (200, {"ok": True})
    assert seen == [(desks, "GET", "/ops/status")]
    assert server.respond(FakeLive(), "GET", "/ops/status", b"")[0] == 503   # started without desks


def test_every_neighborhood_gets_a_desk_and_n1_shares_the_dashboard_log():
    specs = server.desk_specs()
    assert list(specs) == ["n1", "n2", "n3"]
    assert specs["n1"]["state"] == server.STATE
    assert specs["n2"]["state"] == server.STATE / "n2"


def test_other_sites_cannot_drive_the_server():
    """A page on another site can POST text/plain cross-origin without a preflight, and a rebound DNS name
    reaches 127.0.0.1 with its own Host: neither may inject an attack or write a decision."""
    live = FakeLive()
    httpd = server.make_server(live, port=0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    body = json.dumps({"neighborhood": "n1", "meter": "M002", "attack": "bias_voltage"}).encode()

    def code(path, method="GET", data=None, headers=None):
        req = urllib.request.Request(base + path, method=method, data=data, headers=headers or {})
        try:
            return urllib.request.urlopen(req, timeout=5).status
        except urllib.error.HTTPError as e:
            return e.code

    try:
        assert code("/live/inject", "POST", body, {"Content-Type": "text/plain"}) == 415
        assert code("/live/inject", "POST", body, {"Content-Type": "application/json", "Host": "evil.example"}) == 403
        assert code("/live/status", headers={"Host": "evil.example:8502"}) == 403
        assert code("/live/status", headers={"Host": "localhost:5173"}) == 200   # through the twin's Vite proxy
        assert live.calls == []
    finally:
        httpd.shutdown()
        httpd.server_close()
