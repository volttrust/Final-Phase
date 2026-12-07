"""Central Tunis footprints from OpenStreetMap, projected around the twin's districts."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = Path("C:/Users/hayou/Bureau/EnergyMind/assets3d/osm/tunis_centre.osm")
_spec = importlib.util.spec_from_file_location("export_tunis_city", ROOT / "scripts/export_tunis_city.py")
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)

def square(way_id: int, lat: float, lon: float, d: float, tags: str) -> str:
    pts = [(lat, lon), (lat, lon + d), (lat + d, lon + d), (lat + d, lon)]
    nodes = "".join(f'<node id="{way_id * 10 + i}" lat="{a}" lon="{b}"/>' for i, (a, b) in enumerate(pts))
    refs = "".join(f'<nd ref="{way_id * 10 + i}"/>' for i in [0, 1, 2, 3, 0])
    return nodes + f'<way id="{way_id}">{refs}{tags}</way>'

OSM = "<osm>" + square(1, 36.7995, 10.1790, 0.0002, '<tag k="building" v="yes"/>') + square(
    2, 36.7700, 10.1790, 0.0002, '<tag k="building" v="yes"/><tag k="building:levels" v="4"/>'
) + square(3, 36.7700, 10.1900, 0.0002, '<tag k="highway" v="residential"/>') + "</osm>"


def test_project_origin():
    assert m.project(m.LAT0, m.LON0) == (0.0, 0.0)


def test_drops_districts_and_non_buildings_and_reads_levels(tmp_path):
    src = tmp_path / "t.osm"
    src.write_text(OSM)
    b = m.buildings(src)
    assert len(b) == 1  # way 1 sits on the districts, way 3 is a road
    assert b[0]["h"] == pytest.approx(4 * 3 / 7, abs=0.01)
    ring = b[0]["ring"]
    assert ring[0] == ring[-1] and len(ring) >= 4


@pytest.mark.skipif(not SRC.exists(), reason="OSM extract not downloaded")
def test_real_extract(tmp_path):
    out = tmp_path / "c.json"
    m.main(["--src", str(SRC), "--out", str(out)])
    d = json.loads(out.read_text(encoding="utf-8"))
    assert len(d["buildings"]) >= 200
    assert d["attribution"] == "© OpenStreetMap contributors"
    assert out.stat().st_size < 400_000
    for bld in d["buildings"]:
        assert not any(abs(x) <= 64 and abs(z) <= 16 for x, z in bld["ring"])
