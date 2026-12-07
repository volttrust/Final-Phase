"""Download the satellite and terrain tiles the globe intro shows, so it runs with no internet on stage.

Only the fly-in path is covered: the whole world at globe zooms, Tunisia, the north, then Tunis.
Source (free): Sentinel-2 cloudless 2016 by EOX (CC BY 4.0). No terrain: relief froze the flight.
"""
import argparse
import json
import math
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "web/public/tiles"
# tiles the real flight asks for outside the regions below, recorded by running the intro at several
# screen sizes (sat/z/x/y); without them MapLibre stretches a coarser tile: blur
EXTRA = Path(__file__).with_name("intro_tiles_extra.json")
SAT_URL = "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg"
WORLD = (-85.0, -180.0, 85.0, 180.0)
TUNISIA = (30.0, 7.0, 38.0, 12.5)
MEDITERRANEAN = (27.0, 1.0, 43.0, 19.0)  # what the tilted view over Tunisia shows around it
NORTH = (34.0, 7.5, 38.0, 12.5)  # the whole corridor the flight crosses from Tunisia to Tunis
TUNIS = (36.55, 9.85, 37.05, 10.55)
# the twin's own ground: about 8 km around the districts, at the imagery's sharpest zoom
DISTRICTS = (36.763, 10.134, 36.836, 10.224)
# (zoom range, bbox as south, west, north, east)
SAT_REGIONS = [(range(0, 4), WORLD), (range(4, 8), MEDITERRANEAN), (range(8, 11), NORTH), (range(11, 14), TUNIS), (range(14, 15), DISTRICTS)]

Tile = tuple[int, int, int]


def tile(lat: float, lon: float, z: int) -> tuple[int, int]:
    n = 2**z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return min(x, n - 1), min(y, n - 1)


def tiles_for(regions: list[tuple[range, tuple[float, float, float, float]]]) -> list[Tile]:
    out: set[Tile] = set()
    for zooms, (s, w, n, e) in regions:
        for z in zooms:
            x0, y0 = tile(n, w, z)
            x1, y1 = tile(s, e, z)
            out.update((z, x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1))
    return sorted(out)


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "volttrust-intro-tiles/1.0"})
    return urllib.request.urlopen(req, timeout=60).read()


def fetch_all(tiles: list[Tile], url: str, out: Path, ext: str, get: Callable[[str], bytes] = _get) -> int:
    fetched = 0
    for z, x, y in tiles:
        dst = out / str(z) / str(x) / f"{y}.{ext}"
        if dst.exists():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(get(url.format(z=z, x=x, y=y)))
        fetched += 1
        if get is _get:
            time.sleep(0.05)  # be gentle with free public servers
    return fetched


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    a = ap.parse_args(argv)
    sat = tiles_for(SAT_REGIONS)
    for entry in json.loads(EXTRA.read_text()) if EXTRA.exists() else []:
        kind, z, x, y = entry.split("/")
        if kind == "sat":
            sat.append((int(z), int(x), int(y)))
    sat = sorted(set(sat))
    print(f"satellite {len(sat)} tiles")
    fetch_all(sat, SAT_URL, a.out / "sat", "jpg")
    size = sum(p.stat().st_size for p in a.out.rglob("*") if p.is_file())
    print(f"-> {a.out} ({size // 1_048_576} MB)")


if __name__ == "__main__":
    main()
