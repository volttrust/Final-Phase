"""scripts/demo.py: the one-command demo start, tested without starting the servers."""
import http.server
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import demo  # noqa: E402


def test_install_is_off_unless_asked():
    assert demo.parse_args([]).install is False
    assert demo.parse_args(["--install"]).install is True


def test_help_names_every_url(capsys):
    with pytest.raises(SystemExit) as done:
        demo.parse_args(["--help"])
    assert done.value.code == 0
    out = capsys.readouterr().out
    assert all(f"http://localhost:{port}" in out for port in (8501, 5173, 8502))


@pytest.mark.parametrize("text, ok", [
    ("v22.20.0", True), ("v22.12.0\n", True), ("v24.1.0", True), ("v20.19.0", True),
    ("v22.11.0", False), ("v21.7.3", False), ("v20.18.1", False), ("v18.20.4", False), ("", False),
    ("not a version", False),
])
def test_node_version_matches_vite_engines(text, ok):
    assert demo.node_version_ok(text) is ok


def test_missing_modules_lists_only_the_ones_not_installed():
    assert demo.missing_modules(["json", "no_such_module_volttrust"]) == ["no_such_module_volttrust"]


def _listener(host):
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    s = socket.socket(family, socket.SOCK_STREAM)
    s.bind((host, 0))
    s.listen()
    return s


def test_port_in_use_sees_an_ipv4_listener_and_its_release():
    s = _listener("127.0.0.1")
    port = s.getsockname()[1]
    assert demo.port_in_use(port)
    s.close()
    assert not demo.port_in_use(port)


def test_port_in_use_sees_an_ipv6_only_listener():
    """Vite on Node may listen on ::1 only: http://localhost would reach it, so the port is taken."""
    try:
        s = _listener("::1")
    except OSError:
        pytest.skip("no IPv6 loopback here")
    with s:
        assert demo.port_in_use(s.getsockname()[1])


def test_answers_counts_any_http_reply_and_not_a_closed_port():
    server = http.server.HTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)  # replies 501
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert demo.answers(f"http://127.0.0.1:{port}/")
    finally:
        server.shutdown()
        server.server_close()
    assert not demo.answers(f"http://127.0.0.1:{port}/")


def _by_name():
    return {s.name: s for s in demo.services("node")}


def test_dashboard_runs_on_this_python_on_its_printed_port():
    dash = _by_name()["operator dashboard"]
    cmd = list(dash.cmd)
    assert cmd[:4] == [sys.executable, "-m", "streamlit", "run"]
    assert Path(cmd[4]) == ROOT / "app" / "dashboard.py"
    assert cmd[cmd.index("--server.port") + 1] == "8501"
    assert dash.url == "http://localhost:8501"
    assert cmd[cmd.index("--server.address") + 1] == "localhost"
    assert cmd[cmd.index("--server.headless") + 1] == "true"     # no first-run e-mail prompt


def test_twin_runs_vite_on_its_printed_port_and_never_moves():
    twin = _by_name()["3D twin"]
    cmd = list(twin.cmd)
    assert cmd[0] == "node"
    assert Path(cmd[1]) == ROOT / "web" / "node_modules" / "vite" / "bin" / "vite.js"
    assert twin.cwd == ROOT / "web"
    assert cmd[cmd.index("--port") + 1] == "5173"
    assert twin.url == "http://localhost:5173"
    assert "--strictPort" in cmd                                    # a clash fails instead of moving to 5174


def test_live_arena_runs_on_this_python_where_the_twin_proxies_it():
    live = _by_name()["live Arena"]
    cmd = list(live.cmd)
    assert cmd[0] == sys.executable
    assert Path(cmd[1]) == ROOT / "scripts" / "arena_server.py"
    assert cmd[cmd.index("--port") + 1] == "8502" and live.url == "http://localhost:8502"
    vite_config = (ROOT / "web" / "vite.config.ts").read_text(encoding="utf-8")
    assert "'/live': 'http://127.0.0.1:8502'" in vite_config


def _alive(pid):
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"], capture_output=True, text=True)
    return f'"{pid}"' in out.stdout


@pytest.mark.skipif(sys.platform != "win32", reason="launchers that run the real program as a child: Windows venvs")
def test_stop_also_ends_the_program_a_launcher_started():
    """A venv's python.exe on Windows is a launcher; the interpreter running Streamlit is its child."""
    code = ("import subprocess,sys,time;"
            "c=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);"
            "print(c.pid,flush=True);time.sleep(60)")
    launcher = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    child = int(launcher.stdout.readline())
    try:
        demo.stop([launcher])
        assert launcher.poll() is not None
        deadline = time.monotonic() + 5
        while _alive(child) and time.monotonic() < deadline:
            time.sleep(0.2)
        assert not _alive(child)
    finally:
        subprocess.run(["taskkill", "/F", "/PID", str(child)], capture_output=True)
        launcher.stdout.close()


def test_install_runs_only_for_what_is_missing():
    pip = [sys.executable, "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")]
    npm = ["npm", "--prefix", str(ROOT / "web"), "ci"]
    assert demo.install_commands(python=True, web=False, npm="npm") == [pip]
    assert demo.install_commands(python=False, web=True, npm="npm") == [npm]
    assert demo.install_commands(python=True, web=True, npm="npm") == [pip, npm]
    assert demo.install_commands(python=False, web=False, npm="npm") == []
