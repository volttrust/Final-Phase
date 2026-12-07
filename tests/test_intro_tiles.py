"""The globe intro's satellite and terrain tiles are bundled for offline use, only along the fly-in path."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("bundle_intro_tiles", ROOT / "scripts/bundle_intro_tiles.py")
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)


def test_tile_of_tunis():
    assert m.tile(36.8, 10.18, 0) == (0, 0)
    assert m.tile(36.8, 10.18, 13) == (4327, 3194)


def test_whole_world_at_low_zoom_and_tunis_at_high_zoom():
    sat = m.tiles_for(m.SAT_REGIONS)
    assert sum(1 for z, _, _ in sat if z == 2) == 16
    z13 = [(x, y) for z, x, y in sat if z == 13]
    assert (4327, 3194) in z13
    assert len(sat) < 1300  # the flight corridor, not the whole country at every zoom
    assert any(z == 14 for z, _, _ in sat)  # the twin's ground, sharp


def test_fetch_writes_tiles_and_skips_existing(tmp_path):
    calls = []

    def fake(url):
        calls.append(url)
        return b"img"

    tiles = [(1, 0, 1), (1, 1, 1)]
    m.fetch_all(tiles, "https://t/{z}/{y}/{x}.jpg", tmp_path, "jpg", fake)
    m.fetch_all(tiles, "https://t/{z}/{y}/{x}.jpg", tmp_path, "jpg", fake)
    assert (tmp_path / "1" / "0" / "1.jpg").read_bytes() == b"img"
    assert calls == ["https://t/1/1/0.jpg", "https://t/1/1/1.jpg"]
