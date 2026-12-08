"""Start the VoltTrust demo with one command: the operator dashboard, the 3D twin and its live Arena.

    python scripts/demo.py --install    # installs only what is missing, then starts
    python scripts/demo.py              # starts, or says what is missing

    operator dashboard  http://localhost:8501   (Streamlit, app/dashboard.py)
    3D twin             http://localhost:5173   (Vite, web/)
    live Arena          http://localhost:8502   (scripts/arena_server.py: the twin's back end, not a page)

Needs Python 3.10+ and Node.js 20.19+ or 22.12+. --install runs `pip install -r requirements.txt`
with this Python and `npm ci` in web/. Ctrl+C stops all three.
"""
from __future__ import annotations

import argparse
import http.client
import importlib.util
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
VITE = WEB / "node_modules" / "vite" / "bin" / "vite.js"
DASHBOARD_PORT, TWIN_PORT, LIVE_PORT = 8501, 5173, 8502
DASHBOARD_MODULES = ("streamlit", "pandas", "numpy", "pyarrow", "altair", "yaml", "sklearn")
STARTUP_SECONDS = 120


@dataclass(frozen=True)
class Service:
    name: str
    port: int
    cmd: tuple[str, ...]
    cwd: Path

    @property
    def url(self) -> str:
        return f"http://localhost:{self.port}"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python scripts/demo.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--install", action="store_true", help="install what is missing first")
    return parser.parse_args(argv)


def node_version_ok(text: str) -> bool:
    """Vite 8's engines field: ^20.19.0 || >=22.12.0."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", text.strip())
    if not m:
        return False
    v = tuple(int(x) for x in m.groups())
    return (20, 19, 0) <= v < (21, 0, 0) or v >= (22, 12, 0)


def missing_modules(names) -> list[str]:
    return [n for n in names if importlib.util.find_spec(n) is None]


def port_in_use(port: int) -> bool:
    """localhost can mean either loopback address, and a server may listen on only one of them."""
    for host in ("127.0.0.1", "::1"):
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except OSError:
            pass
    return False


_NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # a proxy must not answer for localhost


def answers(url: str) -> bool:
    try:
        _NO_PROXY.open(url, timeout=2).close()
    except urllib.error.HTTPError:
        return True
    except (OSError, http.client.HTTPException):
        return False
    return True


def services(node: str) -> list[Service]:
    # Vite runs under node directly, not through npm: on Windows npm is a .cmd file, so Ctrl+C asks
    # "Terminate batch job (Y/N)?" and stopping it would leave the node process behind.
    return [
        Service("operator dashboard", DASHBOARD_PORT,
                (sys.executable, "-m", "streamlit", "run", str(ROOT / "app" / "dashboard.py"),
                 "--server.port", str(DASHBOARD_PORT), "--server.address", "localhost",
                 "--server.headless", "true"), ROOT),
        Service("3D twin", TWIN_PORT,
                (node, str(VITE), "--port", str(TWIN_PORT), "--strictPort", "--clearScreen", "false"), WEB),
        Service("live Arena", LIVE_PORT,
                (sys.executable, str(ROOT / "scripts" / "arena_server.py"), "--port", str(LIVE_PORT)), ROOT),
    ]


def install_commands(python: bool, web: bool, npm: str) -> list[list[str]]:
    cmds = []
    if python:
        cmds.append([sys.executable, "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")])
    if web:
        cmds.append([npm, "--prefix", str(WEB), "ci"])
    return cmds


def fail(message: str) -> int:
    print(message, file=sys.stderr, flush=True)
    return 1


def stop(procs: list[subprocess.Popen]) -> None:
    for p in procs:
        if p.poll() is not None:
            continue
        if sys.platform == "win32":
            # /T: a venv's python.exe (or a node version shim) is a launcher, and the server is its child.
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            p.terminate()
    for p in procs:
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def run(to_start: list[Service]) -> int:
    print("Starting the " + ", the ".join(s.name for s in to_start) + "...", flush=True)
    procs: list[tuple[Service, subprocess.Popen]] = []
    try:
        for s in to_start:
            procs.append((s, subprocess.Popen(s.cmd, cwd=s.cwd)))
        waiting = {s.name for s in to_start}
        started = time.monotonic()
        while True:
            for s, p in procs:
                if p.poll() is not None:
                    return fail(f"The {s.name} stopped (exit code {p.returncode}), so the demo stops too.")
            if waiting:
                waiting -= {s.name for s, _ in procs if s.name in waiting and answers(s.url)}
                if not waiting:
                    width = max(len(s.name) for s in to_start)
                    print("\nVoltTrust demo is running:", *(f"  {s.name:<{width}}  {s.url}" for s in to_start),
                          "Press Ctrl+C to stop them all.\n", sep="\n", flush=True)
                elif time.monotonic() - started > STARTUP_SECONDS:
                    return fail(f"No answer after {STARTUP_SECONDS} s from the {' and the '.join(sorted(waiting))}.")
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping the demo.", flush=True)
        return 0
    finally:
        stop([p for _, p in procs])


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if sys.version_info < (3, 10):
        return fail(f"Python 3.10 or later is needed; this is {platform.python_version()}.")
    node, npm = shutil.which("node"), shutil.which("npm")
    version = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip() if node else ""
    if not node_version_ok(version):
        found = f"found {version}" if node else "node is not on PATH"
        return fail(f"Node.js 20.19+ or 22.12+ is needed for the 3D twin ({found}): https://nodejs.org")

    missing = missing_modules(DASHBOARD_MODULES)
    web_missing = not VITE.exists()
    if missing or web_missing:
        what = ([f"Python packages ({', '.join(missing)})"] if missing else []) + \
               (["the web app's packages (web/node_modules)"] if web_missing else [])
        if not args.install:
            return fail(f"Missing {' and '.join(what)}.\nInstall them and start: python scripts/demo.py --install")
        if web_missing and not npm:
            return fail("npm is not on PATH; it comes with Node.js: https://nodejs.org")
        for cmd in install_commands(python=bool(missing), web=web_missing, npm=npm or "npm"):
            print("$ " + " ".join(cmd), flush=True)
            if subprocess.run(cmd, cwd=ROOT).returncode:
                return fail("The install failed; see the output above.")

    to_start = services(node)
    taken = [s for s in to_start if port_in_use(s.port)]
    if taken:
        return fail("\n".join(f"Port {s.port} is already taken by another program, so the {s.name} cannot "
                              f"start there. Stop that program and run this again." for s in taken))
    return run(to_start)


if __name__ == "__main__":
    sys.exit(main())
