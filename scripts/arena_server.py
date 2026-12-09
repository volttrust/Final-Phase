"""Live Arena for the 3D twin: attack a home of Neighborhood 1 now and let the detector judge it.

    PYTHONPATH=src python scripts/arena_server.py            # http://127.0.0.1:8502

`python scripts/demo.py` starts it next to the twin, which reaches it through Vite's /live proxy and
keeps offering its recorded runs when it is not running.

    GET  /live/status  {"ready", "error", "neighborhood", "attacks"}
    POST /live/inject  {"neighborhood", "meter", "attack"}  -> a run in the twin's run shape
    GET  /ops/status, /ops/<nid>/queue, /ops/<nid>/incidents/<id>[?alert=]
    POST /ops/<nid>/incidents/<id>/decision   -> the operator desk (app/operator_api.py)

Each attack runs at its default size and length (as scripts/arena_campaign.py), at the first clean
test-month moment where the home is testable: its readings were collected and no alert was already
running. The year itself is never changed (arena.inject attacks a copy).
"""
from __future__ import annotations

import argparse
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pandas as pd

import arena_campaign as campaign
import export_twin_fixtures as fx   # also puts src/, app/ and escalation/ on sys.path
import operator_api as ops   # app/operator_api.py; fx has put app/ on sys.path

from volttrust import arena  # noqa: E402

PORT = 8502
NB = fx.NEIGHBORHOODS[0]
N_MOMENTS = 10
STATE = Path(os.environ.get("VOLTTRUST_STATE", fx.ROOT / "app" / "state"))


def desk_specs() -> dict[str, dict]:
    """Where each neighborhood's operator desk reads and logs. Neighborhood 1 keeps the Streamlit
    dashboard's log, so both screens show the same decisions while both exist."""
    return {nb["id"]: {"label": nb["label"], "data": fx.ROOT / nb["data"], "results": fx.ROOT / nb["results"],
                       "state": STATE if nb["id"] == "n1" else STATE / nb["id"]}
            for nb in fx.NEIGHBORHOODS}


class NotTestable(Exception):
    """No clean moment where this home can be judged for this attack."""


class LiveArena:
    neighborhood = NB["id"]
    attacks = sorted(arena.ATTACKS)

    def __init__(self, data_dir: Path = fx.ROOT / NB["data"]):
        self.data_dir = Path(data_dir)
        self.ready = False
        self.error: str | None = None
        self._lock = threading.Lock()
        self._moments: dict[float, list[pd.Timestamp]] = {}

    def load(self) -> None:
        """Load the year and find its clean moments (~2 min); a failure is kept in `error` and live attacks stay off."""
        try:
            if not (self.data_dir / "meters_true.parquet").exists():
                raise FileNotFoundError(f"{self.data_dir / 'meters_true.parquet'} is missing; "
                                        "rebuild it with: python -m volttrust.sim.simulate --seed 42")
            arena.load(self.data_dir)
            self._nbd = fx.load_neighborhood(NB)
            self._templates = fx.ex.load_templates()
            # the moment search takes ~25 s per attack length: do it before going live, not on a click
            for hours in sorted({campaign.default_hours(arena, a) for a in self.attacks}):
                self._clean_moments(hours)
            self.ready = True
        except Exception as e:   # reported through /live/status; the twin keeps its recorded runs
            self.error = f"{type(e).__name__}: {e}"

    def _clean_moments(self, hours: float) -> list[pd.Timestamp]:
        if hours not in self._moments:
            found = arena.find_clean_moments(hours=hours, n=N_MOMENTS, search=campaign.TEST_MONTHS,
                                             min_testable_share=0.8 if hours <= 24 else 0.4)
            self._moments[hours] = [pd.Timestamp(m["start"]) for m in found]
        return self._moments[hours]

    def inject(self, meter: str, attack: str) -> dict:
        hours = campaign.default_hours(arena, attack)
        with self._lock:   # one arena per process: runs take turns
            moment = next((m for m in self._clean_moments(hours)
                           if arena.testable_meters(m, hours, attack).get(meter) == "ok"), None)
            if moment is None:
                raise NotTestable(f"{meter} has no clean moment in the test months for this attack "
                                  "(missing readings, or an alert already running)")
            try:
                res = arena.inject(meter, attack, start=moment, hours=hours)
            finally:
                arena.reset()
        doc = fx.arena_run_document(res, meter, res["meta"]["meters"], attack, f"live_{attack}_{meter}",
                                    None, None, hours, self._nbd, self._templates)
        doc["meta"]["recorded"] = False
        return doc


def respond(live, method: str, path: str, body: bytes, desks=None) -> tuple[int, dict]:
    if path.startswith("/ops/"):
        if desks is None:
            return 503, {"error": "This server was started without the operator desk."}
        return ops.respond(desks, method, path, body)
    if method == "GET" and path == "/live/status":
        return 200, {"ready": live.ready, "error": live.error, "neighborhood": live.neighborhood,
                     "attacks": live.attacks}
    if method == "GET" and path == "/":   # someone opened the printed URL in a browser
        return 200, {"service": "VoltTrust live Arena, the 3D twin's back end; nothing to see here",
                     "open_the_twin": "http://localhost:5173", "ready": live.ready, "error": live.error,
                     "endpoints": ["GET /live/status", "POST /live/inject", "GET /ops/status", "GET /ops/<nid>/queue",
                                 "GET /ops/<nid>/incidents/<id>", "POST /ops/<nid>/incidents/<id>/decision"]}
    if method != "POST" or path != "/live/inject":
        return 404, {"error": f"no {method} {path}"}
    if not live.ready or live.error:
        return 503, {"error": live.error or "The live Arena is still loading the year."}
    try:
        req = json.loads(body or b"{}")
        nid, meter, attack = req.get("neighborhood"), req.get("meter"), req.get("attack")
    except (ValueError, AttributeError):
        return 400, {"error": "The request is not a JSON object."}
    if nid != live.neighborhood:
        return 404, {"error": f"Live attacks run on {NB['label']} only."}
    if attack not in live.attacks:
        return 422, {"error": f"{attack!r} is not a data attack the Arena can inject."}
    if not isinstance(meter, str) or not meter:
        return 400, {"error": "Name one home (meter)."}
    try:
        return 200, live.inject(meter, attack)
    except NotTestable as e:
        return 409, {"error": str(e)}
    except (ValueError, KeyError) as e:
        return 400, {"error": str(e)}


LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]"}


def refuse(method: str, host: str | None, content_type: str | None) -> tuple[int, dict] | None:
    """Only this machine's pages may drive the server. A rebound DNS name reaches 127.0.0.1 under its own
    Host; another site's page can POST text/plain without a CORS preflight, but not application/json."""
    name = (host or "").rsplit(":", 1)[0] if not (host or "").endswith("]") else host
    if name.lower() not in LOCAL_HOSTS:
        return 403, {"error": "This server answers pages on this machine only."}
    if method == "POST" and (content_type or "").split(";")[0].strip().lower() != "application/json":
        return 415, {"error": "Send the request as application/json."}
    return None


def make_server(live, port: int = PORT, desks=None) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def _answer(self, method: str) -> None:
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else b""
            status, payload = refuse(method, self.headers.get("Host"), self.headers.get("Content-Type")) or respond(
                live, method, self.path, body, desks)
            data = json.dumps(payload, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._answer("GET")

        def do_POST(self):
            self._answer("POST")

        def log_message(self, fmt, *args):   # the twin polls /live/status; keep the console for errors
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=PORT)
    a = ap.parse_args(argv)
    live = LiveArena()
    desks = ops.Desks(desk_specs())
    httpd = make_server(live, a.port, desks)
    threading.Thread(target=live.load, daemon=True).start()    # answer /live/status while the year loads
    threading.Thread(target=desks.load, daemon=True).start()   # and /ops/status while the desks load
    print(f"live Arena on http://127.0.0.1:{a.port}/live/status (loading {NB['label']}); "
          f"operator desk on /ops/status", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
