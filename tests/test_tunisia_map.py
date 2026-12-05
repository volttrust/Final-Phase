"""Tunisia's governorates for the twin's map intro, read from Natural Earth without a GIS library."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = Path("C:/Users/hayou/Bureau/EnergyMind/naturalearth/ne10m/ne_10m_admin_1_states_provinces.shp")
_spec = importlib.util.spec_from_file_location("export_tunisia_map", ROOT / "scripts/export_tunisia_map.py")
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)


def test_simplify_keeps_closed_ring_and_minimum_points():
    ring = [(0, 0), (1, 0.001), (2, 0), (2, 2), (0, 2), (0, 0)]
    out = m.simplify(ring, 0.01)
    assert out[0] == out[-1] and len(out) >= 4 and (1, 0.001) not in out


def test_simplify_never_collapses_a_small_ring_below_four_points():
    ring = [(0, 0), (0.001, 0), (0.001, 0.001), (0, 0)]
    assert len(m.simplify(ring, 1.0)) == 4


def test_project_origin_and_scale():
    assert m.project(9.5, 34.0) == (0.0, 0.0)
    assert m.project(9.5, 41.6)[1] == pytest.approx(1000, abs=0.1)


@pytest.mark.skipif(not SRC.exists(), reason="Natural Earth file not downloaded")
def test_export_has_every_governorate_tunis_islands_and_is_small(tmp_path):
    out = tmp_path / "t.json"
    m.main(["--src", str(SRC), "--out", str(out)])
    d = json.loads(out.read_text())
    assert len(d["governorates"]) == 23  # Natural Earth 1:10m has no separate Ariana (TN-12)
    assert any(g["iso"] == "TN-11" for g in d["governorates"])
    assert max(len(g["rings"]) for g in d["governorates"]) > 1  # islands kept as parts
    assert out.stat().st_size < 100_000
    assert "Natural Earth" in d["source"]
    assert all(g["name"].isprintable() and "�" not in g["name"] for g in d["governorates"])
