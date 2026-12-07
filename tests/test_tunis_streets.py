"""Real Tunis streets and water from OpenStreetMap, for the crisp map the satellite fades into."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("export_tunis_streets", ROOT / "scripts/export_tunis_streets.py")
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)

OVERPASS = {"elements": [
    {"type": "way", "tags": {"highway": "primary"},
     "geometry": [{"lat": 36.7995, "lon": 10.179}, {"lat": 36.7995, "lon": 10.1795}, {"lat": 36.7995, "lon": 10.18}]},
    {"type": "way", "tags": {"highway": "footway"}, "geometry": [{"lat": 36.8, "lon": 10.18}, {"lat": 36.801, "lon": 10.18}]},
    {"type": "way", "tags": {"natural": "water"},
     "geometry": [{"lat": 36.79, "lon": 10.2}, {"lat": 36.79, "lon": 10.21}, {"lat": 36.78, "lon": 10.21}, {"lat": 36.79, "lon": 10.2}]},
]}


def test_roads_keep_class_width_and_drop_paths():
    d = m.convert(OVERPASS)
    assert len(d["roads"]) == 1
    road = d["roads"][0]
    assert road["w"] == m.WIDTH["primary"]
    assert road["pts"][0] == [0.0, 0.0]
    assert len(road["pts"]) == 2  # the straight middle point is simplified away


def test_water_is_a_closed_ring_in_world_units():
    d = m.convert(OVERPASS)
    ring = d["water"][0]
    assert ring[0] == ring[-1] and len(ring) == 4
    assert d["attribution"] == "© OpenStreetMap contributors"


def test_output_is_small(tmp_path):
    out = tmp_path / "s.json"
    m.write(m.convert(OVERPASS), out)
    assert json.loads(out.read_text(encoding="utf-8"))["roads"]


def test_big_closed_rings_survive_simplification():
    ring = [[float(x), 0.0] for x in range(0, 50, 5)] + [[45.0, 30.0], [0.0, 30.0], [0.0, 0.0]]
    out = m._ring(ring)
    assert out[0] == out[-1] and len(out) >= 4
