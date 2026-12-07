"""Build the twin's low-poly Tunisian models with Forma and write them to web/public/models/forma/.

Forma (GPL-3.0, https://github.com/wrong-nebula/forma) is a development tool only: build it outside the
repo and point FORMA_BIN (or --forma) at its CLI. The app never runs it; it only loads the GLBs.

Every model is written in world units (1 unit = 7 m), origin at the base centre, +y up, front facing +z.
Forma is Z-up with its front on -y; its GLB export turns that into +y up with the front on +z.
Forma gives each colour its own material, so each GLB is merged into one mesh with vertex colours:
one geometry and one material per model, which drei <Instances> draws in a single call.
"""
import argparse
import json
import math
import os
import struct
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "web/public/models/forma"
DEFAULT_FORMA = Path("C:/Users/hayou/Bureau/EnergyMind/assets3d/forma/target/release/forma.exe")

# sRGB colours; Forma stores them linear in the GLB, which is what COLOR_0 expects
PALETTE = {
    "lime": (0.97, 0.96, 0.92),  # whitewash
    "shade": (0.88, 0.87, 0.83),  # roof slab and parapet tops
    "stone": (0.82, 0.72, 0.55),  # sandstone plinths and door frames
    "blue": (0.08, 0.36, 0.66),  # Sidi Bou Said doors, shutters and railings
    "tank": (0.78, 0.8, 0.82),
    "trunk": (0.52, 0.4, 0.27),
    "palm": (0.3, 0.52, 0.2),
    "olive": (0.5, 0.58, 0.38),
    "shrub": (0.32, 0.5, 0.26),
    "bloom": (0.8, 0.18, 0.48),  # bougainvillea
    "clay": (0.76, 0.42, 0.27),  # terracotta pots
    "paving": (0.86, 0.82, 0.74),
    "kerb": (0.7, 0.69, 0.66),
    "concrete": (0.72, 0.71, 0.68),
    "steel": (0.55, 0.58, 0.6),
    "steg": (0.42, 0.52, 0.45),  # transformer tank green
    "porcelain": (0.55, 0.36, 0.25),
    "gravel": (0.66, 0.64, 0.6),
    "lamp": (1.0, 0.93, 0.72),
}

MAX_TRIS = 2000
MAX_TRIS_SMALL = 300  # trees and lamps


class Model:
    """A Forma script in the model's own frame: x across, y depth (front on -y), z up from the base."""

    def __init__(self, name: str, small: bool = False):
        self.name = name
        self.small = small
        self.lines: list[str] = []

    def add(self, expr: str, color: str) -> "Model":
        r, g, b = PALETTE[color]
        self.lines.append(f"p{len(self.lines)} = {expr} | color({r}, {g}, {b})")
        return self

    def box(self, sx: float, sy: float, sz: float, x: float, y: float, z: float, color: str, rot=None):
        """A box whose bottom face sits at height z."""
        r = f", rot=({rot[0]}, {rot[1]}, {rot[2]})" if rot else ""
        return self.add(f"box({sx:g}, {sy:g}, {sz:g}, at=({x:g}, {y:g}, {z + sz / 2:g}){r})", color)

    def cyl(self, r: float, h: float, x: float, y: float, z: float, color: str, segs: int = 8):
        return self.add(f"cyl({r:g}, {h:g}, segs={segs}, at=({x:g}, {y:g}, {z + h / 2:g}))", color)

    def blob(self, r: float, h: float, x: float, y: float, z: float, color: str, segs: int = 7):
        """A lumpy low-poly crown, from z to z + h."""
        prof = [(0, 0), (r * 0.7, h * 0.12), (r, h * 0.45), (r * 0.75, h * 0.85), (0, h)]
        pts = ", ".join(f"({a:g}, {b:g})" for a, b in prof)
        return self.add(f"revolve([{pts}], segs={segs}) | move({x:g}, {y:g}, {z:g})", color)

    def script(self) -> str:
        return "\n".join(self.lines) + "\n"


# ---------------------------------------------------------------- trees and gardens


def palm(height: float, name: str) -> Model:
    m = Model(name, small=True)
    lean = height * 0.08
    m.add(f"tube([(0, 0, 0.06), ({lean * 0.3:g}, 0, {height * 0.5:g}), ({lean:g}, 0, {height:g})], r=0.06)", "trunk")
    m.cyl(0.11, 0.08, 0, 0, 0, "trunk", segs=6)  # root flare
    for k in range(6):
        a = k * 60 + 15
        dx, dy = math.cos(math.radians(a)) * 0.38, math.sin(math.radians(a)) * 0.38
        m.add(
            f"box(0.8, 0.2, 0.02, rot=(0, 28, {a}), at=({lean + dx:g}, {dy:g}, {height - 0.12:g}))",
            "palm",
        )
    m.cyl(0.07, 0.1, lean, 0, height - 0.12, "trunk", segs=5)  # dates
    return m


def olive() -> Model:
    m = Model("olive", small=True)
    m.add("tube([(0, 0, 0.01), (0.06, 0.02, 0.25), (0.02, 0.04, 0.45)], r=0.05)", "trunk")
    m.blob(0.38, 0.42, 0.02, 0.02, 0.35, "olive", segs=7)
    m.blob(0.22, 0.28, 0.2, -0.12, 0.42, "olive", segs=6)
    return m


def shrub() -> Model:
    m = Model("shrub", small=True)
    m.blob(0.2, 0.26, 0, 0, 0, "shrub", segs=6)
    m.blob(0.12, 0.16, 0.12, -0.06, 0.12, "bloom", segs=5)
    return m


def planter() -> Model:
    m = Model("planter", small=True)
    m.add("cone(0.1, 0.13, 0.18, segs=8) | move(0, 0, 0.09)", "clay")
    m.blob(0.13, 0.22, 0, 0, 0.16, "shrub", segs=6)
    return m


def garden() -> Model:
    """A walled courtyard garden for the strip between the two feeder streets: 3.6 by 1.8."""
    m, w, d = Model("garden"), 3.6, 1.8
    m.box(w, d, 0.02, 0, 0, 0, "paving")
    for sy in (-1, 1):
        m.box(w, 0.08, 0.2, 0, sy * (d - 0.08) / 2, 0, "lime")
    for sx in (-1, 1):
        m.box(0.08, d - 0.16, 0.2, sx * (w - 0.08) / 2, 0, 0, "lime")
        m.box(0.3, 0.1, 0.24, sx * 0.4, -(d - 0.08) / 2, 0, "stone")  # gate posts
    for x, y in [(-1.2, -0.3), (1.25, 0.35)]:
        m.add(f"tube([({x:g}, {y:g}, 0.05), ({x + 0.06:g}, {y:g}, 0.25), ({x + 0.02:g}, {y + 0.03:g}, 0.45)], r=0.05)", "trunk")
        m.blob(0.36, 0.4, x + 0.02, y + 0.03, 0.35, "olive", segs=7)
    for x in (-0.9, 0.0, 0.9):  # a bed of shrubs along the back wall
        m.blob(0.2, 0.24, x, 0.55, 0.02, "shrub", segs=6)
    for x in (-1.6, 1.6):  # bougainvillea spilling over the wall corners
        m.blob(0.26, 0.34, x, 0.7, 0.1, "bloom", segs=6)
    for x in (-0.25, 0.25):
        m.add(f"cone(0.09, 0.12, 0.16, segs=8) | move({x:g}, -0.6, 0.1)", "clay")
    m.cyl(0.22, 0.12, 0, 0, 0.02, "stone", segs=10)  # fountain basin
    m.cyl(0.17, 0.02, 0, 0, 0.13, "blue", segs=10)
    return m


# ---------------------------------------------------------------- street furniture


def pole() -> Model:
    """A concrete feeder pole: the crossarm runs across the street, the line rests at 2.6."""
    m = Model("pole", small=True)
    m.add("cone(0.07, 0.045, 2.68, segs=6) | move(0, 0, 1.34)", "concrete")
    m.box(0.06, 0.7, 0.06, 0, 0, 2.48, "concrete")
    for y in (-0.28, 0, 0.28):
        m.cyl(0.03, 0.08, 0, y, 2.54, "porcelain", segs=6)
    return m


def lamp() -> Model:
    """A street lamp whose arm reaches over the road, toward +z."""
    m = Model("lamp", small=True)
    m.cyl(0.035, 1.35, 0, 0, 0, "steel", segs=6)
    m.cyl(0.06, 0.1, 0, 0, 0, "steel", segs=6)
    m.box(0.03, 0.42, 0.03, 0, -0.2, 1.33, "steel")
    m.box(0.1, 0.16, 0.04, 0, -0.42, 1.3, "steel")
    m.box(0.08, 0.13, 0.02, 0, -0.42, 1.28, "lamp")
    return m


def sidewalk() -> Model:
    """A 2-unit stretch of pavement with its kerb on the road side (+z)."""
    m = Model("sidewalk", small=True)
    m.box(2.0, 0.4, 0.04, 0, 0.02, 0, "paving")
    m.box(2.0, 0.06, 0.06, 0, -0.2, 0, "kerb")
    return m


# ---------------------------------------------------------------- the grid


def _parapet(m: Model, w: float, d: float, z: float, x: float = 0, y: float = 0, merlons: bool = False):
    t, h = 0.05, 0.1
    m.box(w, d, 0.03, x, y, z, "shade")  # roof slab lip
    for sy in (-1, 1):
        m.box(w, t, h, x, y + sy * (d - t) / 2, z, "lime")
    for sx in (-1, 1):
        m.box(t, d - 2 * t, h, x + sx * (w - t) / 2, y, z, "lime")
    if merlons:
        n = max(3, int(w / 0.22))
        for i in range(n):
            mx = x - w / 2 + (i + 0.5) * w / n
            m.box(0.07, t, 0.06, mx, y - (d - t) / 2, z + h, "lime")




def _fence(m: Model, w: float, d: float, h: float, gate: float = 0.0):
    t = 0.02
    m.box(w, t, h, 0, d / 2, 0, "steel")
    for sx in (-1, 1):
        m.box(t, d, h, sx * w / 2, 0, 0, "steel")
    side = (w - gate) / 2
    for sx in (-1, 1):
        m.box(side, t, h, sx * (gate / 2 + side / 2), -d / 2, 0, "steel")
    n = int(w / 0.6)
    for i in range(n + 1):
        for y in (-d / 2, d / 2):
            m.box(0.04, 0.04, h + 0.05, -w / 2 + i * w / n, y, 0, "concrete")


def transformer() -> Model:
    """The district MV/LV transformer on its fenced pad.

    The MV line arrives at (0, 3.2, +1.2) and the two feeders leave from (0, 2.6, 0), in the twin's frame.
    """
    m = Model("transformer")
    m.box(2.6, 2.6, 0.06, 0, 0, 0, "gravel")
    _fence(m, 2.5, 2.5, 0.42, gate=0.6)
    m.box(1.0, 0.75, 0.08, -0.45, 0.1, 0.06, "concrete")
    m.box(0.8, 0.55, 0.75, -0.45, 0.1, 0.14, "steg")
    for i in range(5):  # cooling fins
        m.box(0.03, 0.12, 0.6, -0.8 + i * 0.09, 0.45, 0.2, "steg")
    for x in (-0.65, -0.45, -0.25):
        m.cyl(0.035, 0.16, x, 0.1, 0.89, "porcelain", segs=6)
    m.cyl(0.09, 0.3, -0.45, -0.15, 0.89, "steg", segs=8)  # conservator
    # LV gantry: the feeder lines leave from its crossarm
    m.add("cone(0.08, 0.05, 2.7, segs=6) | move(0, 0, 1.35)", "concrete")
    m.box(0.07, 0.9, 0.07, 0, 0, 2.5, "concrete")
    for y in (-0.35, 0.35):
        m.cyl(0.03, 0.08, 0, y, 2.57, "porcelain", segs=6)
    # MV pole at the back (+z in the twin, -y here), crossarm at 3.2
    m.add("cone(0.08, 0.05, 3.3, segs=6) | move(0, -1.2, 1.65)", "concrete")
    m.box(0.8, 0.07, 0.07, 0, -1.2, 3.1, "concrete")
    for x in (-0.3, 0, 0.3):
        m.cyl(0.03, 0.1, x, -1.2, 3.17, "porcelain", segs=6)
    m.box(0.3, 0.2, 0.45, 0.75, 0.75, 0.06, "lime")  # LV cabinet
    m.box(0.2, 0.02, 0.3, 0.75, 0.64, 0.12, "blue")
    return m


def substation() -> Model:
    """The HV/MV substation feeding the districts: 5.2 by 3.6. The MV lines leave at (0, 3.2, -1.5)."""
    m, w, d = Model("substation"), 5.2, 3.6
    m.box(w, d, 0.05, 0, 0, 0, "gravel")
    _fence(m, w - 0.1, d - 0.1, 0.5, gate=0.9)
    # control building at the street side
    m.box(1.6, 0.9, 0.85, -1.5, -1.05, 0.05, "lime")
    _parapet(m, 1.6, 0.9, 0.9, x=-1.5, y=-1.05)
    m.box(0.26, 0.02, 0.45, -1.5, -1.51, 0.05, "blue")
    for x in (-2.0, -1.0):
        m.box(0.24, 0.02, 0.18, x, -1.51, 0.45, "blue")
    # two power transformers
    for x in (0.6, 1.8):
        m.box(0.9, 0.7, 0.12, x, 0.2, 0.05, "concrete")
        m.box(0.75, 0.55, 0.7, x, 0.2, 0.17, "steg")
        for i in range(4):
            m.box(0.03, 0.12, 0.55, x - 0.3 + i * 0.2, 0.53, 0.22, "steg")
        for dx in (-0.22, 0, 0.22):
            m.cyl(0.04, 0.3, x + dx, 0.2, 0.87, "porcelain", segs=6)
    # busbar gantries over the transformers, and the outgoing MV gantry at the back
    for y in (1.2, -0.45):
        for x in (-0.2, 2.6):
            m.box(0.1, 0.1, 2.0 if y > 0 else 1.7, x, y, 0.05, "steel")
        top = 2.05 if y > 0 else 1.75
        m.box(2.9, 0.08, 0.08, 1.2, y, top, "steel")
        for x in (0.6, 1.2, 1.8):
            m.cyl(0.03, 0.16, x, y, top - 0.16, "porcelain", segs=6)
    m.box(0.03, 1.65, 0.03, 1.2, 0.38, 1.75, "steel")  # bus link
    # the MV exit: a tall concrete gantry on the axis, toward the avenue (-z in the twin is +y here)
    m.add("cone(0.09, 0.06, 3.3, segs=6) | move(0, 1.5, 1.7)", "concrete")
    m.box(0.9, 0.08, 0.08, 0, 1.5, 3.12, "concrete")
    for x in (-0.3, 0, 0.3):
        m.cyl(0.03, 0.1, x, 1.5, 3.2, "porcelain", segs=6)
    return m


MODELS = [lambda: palm(1.7, "palm-s"), lambda: palm(2.2, "palm-m"), lambda: palm(2.8, "palm-l"),
          olive, shrub, planter, garden, pole, lamp, sidewalk, transformer, substation]


# ---------------------------------------------------------------- GLB


def read_glb(data: bytes) -> tuple[dict, bytes]:
    magic, _version, _length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF":
        raise ValueError("not a GLB file")
    jlen, jtype = struct.unpack_from("<I4s", data, 12)
    doc = json.loads(data[20:20 + jlen])
    off = 20 + jlen
    blen, _btype = struct.unpack_from("<I4s", data, off)
    return doc, data[off + 8:off + 8 + blen]


_COMP = {5126: ("f", 4), 5125: ("I", 4), 5123: ("H", 2), 5121: ("B", 1)}
_SIZE = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}


def _accessor(doc: dict, binary: bytes, i: int) -> list[tuple]:
    acc = doc["accessors"][i]
    view = doc["bufferViews"][acc["bufferView"]]
    fmt, size = _COMP[acc["componentType"]]
    n = _SIZE[acc["type"]]
    stride = view.get("byteStride", size * n)
    base = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    return [struct.unpack_from(f"<{n}{fmt}", binary, base + k * stride) for k in range(acc["count"])]


def _rotate(q: list[float], v: tuple) -> tuple:
    x, y, z, w = q
    vx, vy, vz = v
    # v + 2w(q×v) + 2q×(q×v)
    cx, cy, cz = y * vz - z * vy + w * vx, z * vx - x * vz + w * vy, x * vy - y * vx + w * vz
    return (vx + 2 * (y * cz - z * cy), vy + 2 * (z * cx - x * cz), vz + 2 * (x * cy - y * cx))


def _transform(node: dict):
    """Forma shares one mesh between identical parts and places the copies with node TRS."""
    if "matrix" in node:
        raise ValueError(f"node {node.get('name')} has a matrix; expected TRS")
    t = node.get("translation", [0, 0, 0])
    r = node.get("rotation", [0, 0, 0, 1])
    s = node.get("scale", [1, 1, 1])

    def point(v):
        x, y, z = _rotate(r, (v[0] * s[0], v[1] * s[1], v[2] * s[2]))
        return (x + t[0], y + t[1], z + t[2])

    def normal(v):
        x, y, z = _rotate(r, (v[0] / s[0], v[1] / s[1], v[2] / s[2]))
        k = math.sqrt(x * x + y * y + z * z) or 1
        return (x / k, y / k, z / k)

    return point, normal


def merge_glb(data: bytes) -> tuple[bytes, dict]:
    """One mesh, one material: every primitive's material colour becomes its vertices' COLOR_0."""
    doc, binary = read_glb(data)
    pos, nrm, col, idx = [], [], [], []
    for node in doc["nodes"]:
        if "children" in node:
            raise ValueError(f"node {node.get('name')} has children; expected a flat scene")
        if "mesh" not in node:
            continue
        point, normal = _transform(node)
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            mat = doc["materials"][prim["material"]] if "material" in prim else {}
            rgba = mat.get("pbrMetallicRoughness", {}).get("baseColorFactor", [1, 1, 1, 1])
            p = [point(v) for v in _accessor(doc, binary, prim["attributes"]["POSITION"])]
            n = [normal(v) for v in _accessor(doc, binary, prim["attributes"]["NORMAL"])]
            base = len(pos)
            pos += p
            nrm += n
            col += [tuple(rgba[:3])] * len(p)
            idx += [base + i[0] for i in _accessor(doc, binary, prim["indices"])]
    lo = [min(v[k] for v in pos) for k in range(3)]
    hi = [max(v[k] for v in pos) for k in range(3)]
    wide = len(pos) > 65535
    ifmt, itype = ("I", 5125) if wide else ("H", 5123)
    chunks = [
        b"".join(struct.pack("<3f", *v) for v in pos),
        b"".join(struct.pack("<3f", *v) for v in nrm),
        b"".join(struct.pack("<3f", *v) for v in col),
        b"".join(struct.pack(f"<{ifmt}", i) for i in idx),
    ]
    views, blob = [], b""
    for c in chunks:
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(c)})
        blob += c + b"\0" * (-len(c) % 4)
    out = {
        "asset": {"version": "2.0", "generator": "Forma + scripts/generate_forma_models.py"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": "model"}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "COLOR_0": 2},
                                    "indices": 3, "material": 0}]}],
        "materials": [{"name": "palette", "pbrMetallicRoughness": {
            "baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 0.9}}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(pos), "type": "VEC3", "min": lo, "max": hi},
            {"bufferView": 1, "componentType": 5126, "count": len(nrm), "type": "VEC3"},
            {"bufferView": 2, "componentType": 5126, "count": len(col), "type": "VEC3"},
            {"bufferView": 3, "componentType": itype, "count": len(idx), "type": "SCALAR"},
        ],
        "bufferViews": views,
        "buffers": [{"byteLength": len(blob)}],
    }
    js = json.dumps(out, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    body = struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(blob), b"BIN\0") + blob
    glb = struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body
    return glb, {"tris": len(idx) // 3, "min": lo, "max": hi}


def check(name: str, small: bool, info: dict) -> None:
    budget = MAX_TRIS_SMALL if small else MAX_TRIS
    if info["tris"] > budget:
        raise SystemExit(f"{name}: {info['tris']} triangles, over the budget of {budget}")
    if abs(info["min"][1]) > 0.02:
        raise SystemExit(f"{name}: base at y = {info['min'][1]:.3f}, expected 0")


def build(model: Model, forma: Path, out: Path) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        src, glb = Path(tmp) / f"{model.name}.forma", Path(tmp) / f"{model.name}.glb"
        src.write_text(model.script())
        run = subprocess.run([str(forma), "eval", "--scene", "--no-fs", "--out", str(glb), str(src)],
                             capture_output=True, text=True)
        if run.returncode != 0:
            raise SystemExit(f"{model.name}: forma failed\n{run.stdout}{run.stderr}")
        merged, info = merge_glb(glb.read_bytes())
    check(model.name, model.small, info)
    (out / f"{model.name}.glb").write_bytes(merged)
    return info


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--forma", type=Path, default=Path(os.environ.get("FORMA_BIN", DEFAULT_FORMA)))
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--only", nargs="*", help="model names to rebuild")
    a = ap.parse_args(argv)
    if not a.forma.exists():
        raise SystemExit(f"Forma CLI not found at {a.forma}; build it and set FORMA_BIN")
    a.out.mkdir(parents=True, exist_ok=True)
    for make in MODELS:
        model = make()
        if a.only and model.name not in a.only:
            continue
        info = build(model, a.forma, a.out)
        size = [round(info["max"][k] - info["min"][k], 2) for k in range(3)]
        print(f"{model.name:14} {info['tris']:5} tris  size {size}  top {info['max'][1]:.2f}")


if __name__ == "__main__":
    main()
