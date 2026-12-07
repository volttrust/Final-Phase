"""Real Tunis streets and water (OpenStreetMap, ODbL) for the crisp map the satellite fades into.

Fetches once from Overpass (about 20 km around the districts) and writes world units, simplified.
Same projection as export_tunis_city.py: 1 unit = 7 m, x east, z south.
"""
import argparse
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_tunis_city import ATTRIBUTION, project  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "web/public/fixtures/tunis_streets.json"
BBOX = (36.70, 10.05, 36.90, 10.31)  # south, west, north, east: the far satellite ring
ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]
# road width in world units by class; anything else (paths, service roads) is left out
WIDTH = {"motorway": 2.6, "trunk": 2.2, "primary": 1.9, "secondary": 1.6, "tertiary": 1.3,
         "residential": 0.8, "unclassified": 0.8}
for _k in ("motorway", "trunk", "primary", "secondary"):
    WIDTH[f"{_k}_link"] = WIDTH[_k] * 0.7
TOLERANCE = 0.5  # units: 3.5 m


def _dp(pts: list[list[float]], tol: float) -> list[list[float]]:
    if len(pts) < 3:
        return pts
    (x0, z0), (x1, z1) = pts[0], pts[-1]
    dx, dz = x1 - x0, z1 - z0
    norm = math.hypot(dx, dz) or 1e-9
    far, idx = -1.0, 0
    for i in range(1, len(pts) - 1):
        d = abs(dz * (pts[i][0] - x0) - dx * (pts[i][1] - z0)) / norm
        if d > far:
            far, idx = d, i
    if far <= tol:
        return [pts[0], pts[-1]]
    return _dp(pts[: idx + 1], tol)[:-1] + _dp(pts[idx:], tol)


def _ring(ring: list[list[float]]) -> list[list[float]]:
    """Simplifies a closed ring by splitting it at its farthest point, so both halves keep their ends."""
    if len(ring) <= 8:
        return ring
    far = max(range(len(ring)), key=lambda i: math.dist(ring[0], ring[i]))
    out = _dp(ring[: far + 1], TOLERANCE)[:-1] + _dp(ring[far:], TOLERANCE)
    return out if len(out) >= 4 else ring


def _line(geometry: list[dict]) -> list[list[float]]:
    return [list(project(g["lat"], g["lon"])) for g in geometry]


def _stitch(parts: list[list[list[float]]]) -> list[list[list[float]]]:
    """Joins open outer member ways end to end into closed rings; unclosable leftovers are dropped."""
    rings, parts = [], [p for p in parts if len(p) > 1]
    while parts:
        ring = parts.pop(0)
        grown = True
        while ring[0] != ring[-1] and grown:
            grown = False
            for i, p in enumerate(parts):
                if p[0] == ring[-1]:
                    ring += p[1:]
                elif p[-1] == ring[-1]:
                    ring += p[::-1][1:]
                elif p[-1] == ring[0]:
                    ring = p[:-1] + ring
                elif p[0] == ring[0]:
                    ring = p[::-1][:-1] + ring
                else:
                    continue
                parts.pop(i)
                grown = True
                break
        if ring[0] == ring[-1] and len(ring) >= 4:
            rings.append(ring)
    return rings


def convert(data: dict) -> dict:
    roads, water = [], []
    for el in data["elements"]:
        tags = el.get("tags", {})
        if el["type"] == "way" and tags.get("highway") in WIDTH and el.get("geometry"):
            pts = _dp(_line(el["geometry"]), TOLERANCE)
            roads.append({"w": WIDTH[tags["highway"]], "pts": pts})
        elif el["type"] == "way" and el.get("geometry") and (tags.get("natural") == "water" or tags.get("waterway") == "riverbank"):
            ring = _line(el["geometry"])
            if ring[0] == ring[-1] and len(ring) >= 4:
                water.append(_ring(ring))
        elif el["type"] == "relation" and tags.get("natural") == "water":
            outers = [_line(mb["geometry"]) for mb in el.get("members", []) if mb.get("role") == "outer" and mb.get("geometry")]
            water += [_ring(r) for r in _stitch(outers)]
    return {"roads": roads, "water": water, "attribution": ATTRIBUTION}


def write(data: dict, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")


def fetch() -> dict:
    s, w, n, e = BBOX
    highway = "|".join(sorted(WIDTH))
    q = (f'[out:json][timeout:180];(way["highway"~"^({highway})$"]({s},{w},{n},{e});'
         f'way["natural"="water"]({s},{w},{n},{e});relation["natural"="water"]({s},{w},{n},{e});'
         f'way["waterway"="riverbank"]({s},{w},{n},{e}););out geom;')
    body = urllib.parse.urlencode({"data": q}).encode()
    for attempt in range(6):
        url = ENDPOINTS[attempt % len(ENDPOINTS)]
        try:
            req = urllib.request.Request(url, data=body, headers={"User-Agent": "volttrust-streets/1.0"})
            return json.loads(urllib.request.urlopen(req, timeout=240).read())
        except Exception as exc:  # busy public servers: back off and try the next mirror
            print(f"{url}: {exc}; retrying")
            time.sleep(5 * 2**attempt)
    raise SystemExit("Overpass unavailable")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--src", type=Path, help="a saved Overpass JSON answer, instead of fetching (Python's certificates can be stale)")
    a = ap.parse_args(argv)
    data = convert(json.loads(a.src.read_text(encoding="utf-8")) if a.src else fetch())
    write(data, a.out)
    print(f"{len(data['roads'])} roads, {len(data['water'])} water areas -> {a.out} ({a.out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
