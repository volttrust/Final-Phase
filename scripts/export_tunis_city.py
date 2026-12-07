"""Central Tunis building footprints (OpenStreetMap, ODbL) for the city around the twin's districts.

Input: an OSM XML extract (api.openstreetmap.org/api/0.6/map). Keep it outside the repo; only the JSON is committed.
World units: 1 unit = 7 m, x east, z south, origin at LAT0/LON0. Buildings over the districts are dropped.
"""
import argparse
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SRC = Path("C:/Users/hayou/Bureau/EnergyMind/assets3d/osm/tunis_centre.osm")
DEFAULT_OUT = ROOT / "web/public/fixtures/tunis_city.json"
LAT0, LON0 = 36.7995, 10.1790
METRES_PER_UNIT = 7
LEVEL_M = 3
DEFAULT_LEVELS = 3
EXCLUDE = (64, 16)  # |x| and |z| of the districts, avenue and substation
ATTRIBUTION = "© OpenStreetMap contributors"


def project(lat: float, lon: float) -> tuple[float, float]:
    x = (lon - LON0) * math.cos(math.radians(LAT0)) * 111_320 / METRES_PER_UNIT
    z = -(lat - LAT0) * 110_540 / METRES_PER_UNIT
    return round(x, 1) + 0.0, round(z, 1) + 0.0


def _height(tags: dict[str, str]) -> float:
    try:
        metres = float(tags["building:levels"]) * LEVEL_M
    except (KeyError, ValueError):
        try:
            metres = float(tags["height"].rstrip(" m"))
        except (KeyError, ValueError):
            metres = DEFAULT_LEVELS * LEVEL_M
    return round(min(6.0, max(0.6, metres / METRES_PER_UNIT)), 2)


def buildings(src: Path) -> list[dict]:
    root = ET.parse(src).getroot()
    nodes = {n.get("id"): (float(n.get("lat")), float(n.get("lon"))) for n in root.iter("node")}
    out = []
    for way in root.iter("way"):
        tags = {t.get("k"): t.get("v") for t in way.iter("tag")}
        if "building" not in tags:
            continue
        refs = [r.get("ref") for r in way.iter("nd")]
        if len(refs) < 4 or refs[0] != refs[-1] or any(r not in nodes for r in refs):
            continue
        ring = [list(project(*nodes[r])) for r in refs]
        if any(abs(x) <= EXCLUDE[0] and abs(z) <= EXCLUDE[1] for x, z in ring):
            continue
        out.append({"h": _height(tags), "ring": ring})
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", type=Path, default=DEFAULT_SRC)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    a = ap.parse_args(argv)
    data = {"buildings": buildings(a.src), "attribution": ATTRIBUTION}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"{len(data['buildings'])} buildings -> {a.out} ({a.out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
