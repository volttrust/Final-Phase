"""The Forma models are one vertex-coloured mesh each, in world units, sized to their slots in the twin."""
import importlib.util
import json
import os
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("generate_forma_models", ROOT / "scripts/generate_forma_models.py")
g = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g)

OUT = ROOT / "web/public/models/forma"
NAMES = [make().name for make in g.MODELS]


def glb(doc: dict, binary: bytes) -> bytes:
    js = json.dumps(doc).encode()
    js += b" " * (-len(js) % 4)
    binary += b"\0" * (-len(binary) % 4)
    body = struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(binary), b"BIN\0") + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body


def two_triangles() -> bytes:
    """Forma's shape of output: one triangle mesh shared by two nodes, the second moved and turned."""
    pos = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
    nrm = struct.pack("<9f", 0, 0, 1, 0, 0, 1, 0, 0, 1)
    idx = struct.pack("<3H", 0, 1, 2) + b"\0\0"
    binary = pos + nrm + idx
    doc = {
        "asset": {"version": "2.0"},
        "nodes": [
            {"mesh": 0, "name": "a"},
            # a quarter turn about y, then 2 along x
            {"mesh": 0, "name": "b", "translation": [2, 0, 0], "rotation": [0, 0.7071068, 0, 0.7071068]},
        ],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}, "indices": 2, "material": 0}]}],
        "materials": [{"pbrMetallicRoughness": {"baseColorFactor": [0.1, 0.2, 0.3, 1]}}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"},
            {"bufferView": 1, "componentType": 5126, "count": 3, "type": "VEC3"},
            {"bufferView": 2, "componentType": 5123, "count": 3, "type": "SCALAR"},
        ],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": 36},
            {"buffer": 0, "byteOffset": 36, "byteLength": 36},
            {"buffer": 0, "byteOffset": 72, "byteLength": 6},
        ],
        "buffers": [{"byteLength": len(binary)}],
    }
    return glb(doc, binary)


def accessor(doc, binary, name):
    prim = doc["meshes"][0]["primitives"][0]
    i = prim["attributes"][name] if name in prim["attributes"] else prim[name]
    return g._accessor(doc, binary, i)


def test_merge_bakes_node_transforms_and_material_colours():
    merged, info = g.merge_glb(two_triangles())
    doc, binary = g.read_glb(merged)
    assert len(doc["meshes"]) == 1 and len(doc["materials"]) == 1
    pos = accessor(doc, binary, "POSITION")
    assert info["tris"] == 2 and len(pos) == 6
    # (1, 0, 0) turned a quarter about y lands on (0, 0, -1), then moves 2 along x
    assert pos[4] == pytest.approx((2, 0, -1), abs=1e-5)
    assert accessor(doc, binary, "NORMAL")[3] == pytest.approx((1, 0, 0), abs=1e-5)
    assert all(c == pytest.approx((0.1, 0.2, 0.3)) for c in accessor(doc, binary, "COLOR_0"))
    assert [i[0] for i in accessor(doc, binary, "indices")] == [0, 1, 2, 3, 4, 5]


def test_box_sits_on_its_base_height():
    m = g.Model("t").box(1, 2, 0.4, 0, 0, 0.1, "lime")
    assert "at=(0, 0, 0.3)" in m.script()


def test_rejects_models_over_budget_or_off_the_ground():
    with pytest.raises(SystemExit, match="over the budget"):
        g.check("palm", True, {"tris": 301, "min": [0, 0, 0]})
    with pytest.raises(SystemExit, match="base at"):
        g.check("home", False, {"tris": 10, "min": [0, -0.2, 0]})


def load(name: str):
    doc, binary = g.read_glb((OUT / f"{name}.glb").read_bytes())
    acc = doc["accessors"][doc["meshes"][0]["primitives"][0]["attributes"]["POSITION"]]
    tris = doc["accessors"][doc["meshes"][0]["primitives"][0]["indices"]]["count"] // 3
    return doc, acc["min"], acc["max"], tris


@pytest.mark.parametrize("name", NAMES)
def test_bundled_model_is_one_instanceable_mesh_on_its_base(name):
    doc, lo, hi, tris = load(name)
    assert len(doc["meshes"]) == 1 and len(doc["meshes"][0]["primitives"]) == 1
    assert "COLOR_0" in doc["meshes"][0]["primitives"][0]["attributes"]
    assert len(doc["materials"]) == 1 and "images" not in doc
    small = name.startswith(("palm", "olive", "shrub", "planter", "pole", "lamp", "sidewalk"))
    assert tris <= (g.MAX_TRIS_SMALL if small else g.MAX_TRIS)
    assert abs(lo[1]) < 0.02


def test_bundled_models_fit_the_size_budget():
    assert sum(p.stat().st_size for p in OUT.glob("*.glb")) < 3_000_000
    assert sorted(p.stem for p in OUT.glob("*.glb")) == sorted(NAMES)


def test_grid_models_meet_the_lines_where_the_twin_draws_them():
    _, lo, hi, _ = load("pole")
    assert 2.6 <= hi[1] <= 2.75  # the feeder rests at 2.6
    _, lo, hi, _ = load("transformer")
    assert hi[1] == pytest.approx(3.3, abs=0.05) and hi[2] == pytest.approx(1.3, abs=0.05)  # MV pole at z = 1.2
    _, lo, hi, _ = load("substation")
    assert hi[1] >= 3.2 and lo[2] == pytest.approx(-1.8, abs=0.05)  # MV exit at z = -1.5


@pytest.mark.skipif(not Path(os.environ.get("FORMA_BIN", g.DEFAULT_FORMA)).exists(), reason="Forma CLI not built")
def test_rebuild_reproduces_the_bundled_models(tmp_path):
    g.main(["--out", str(tmp_path)])
    for name in NAMES:
        assert (tmp_path / f"{name}.glb").read_bytes() == (OUT / f"{name}.glb").read_bytes(), name
