"""Tunisia's governorates (23 in Natural Earth 1:10m, which has no separate Ariana) for the twin's map intro: Natural Earth admin-1 (public domain) to a small JSON.

The shapefile is read with struct, so no GIS library is needed. Keep the Natural Earth download outside the repo.
"""
import argparse
import json
import math
import os
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SRC = Path(os.environ.get(
    "NATURAL_EARTH_SHP",
    "C:/Users/hayou/Bureau/EnergyMind/naturalearth/ne10m/ne_10m_admin_1_states_provinces.shp",
))
DEFAULT_OUT = ROOT / "web/public/fixtures/tunisia.json"
LON0, LAT0 = 9.5, 34.0
K = 1000 / 7.6  # the country is about 7.6 degrees tall: about 1000 units
TOL = 0.003  # degrees: smaller gaps between neighbouring governorates
TUNIS = "TN-11"

Point = tuple[float, float]


def read_dbf(path: Path) -> list[dict[str, str]]:
    b = path.read_bytes()
    n, header_len, record_len = struct.unpack("<4xIHH", b[:12])
    fields, i = [], 32
    while b[i] != 0x0D:
        fields.append((b[i:i + 11].split(b"\0")[0].decode("ascii"), b[i + 16]))
        i += 32
    rows = []
    for r in range(n):
        pos = header_len + r * record_len + 1  # skip the deletion flag
        row = {}
        for name, size in fields:
            row[name] = _text(b[pos:pos + size])
            pos += size
        rows.append(row)
    return rows


def _text(raw: bytes) -> str:
    raw = raw.split(b"\0")[0]
    try:
        return raw.decode("utf-8").strip()
    except UnicodeDecodeError:  # some Natural Earth names are Latin-1 despite the .cpg
        return raw.decode("latin-1").strip()


def read_polygons(path: Path) -> list[list[list[Point]]]:
    b = path.read_bytes()
    out, pos = [], 100
    while pos < len(b):
        _, words = struct.unpack(">ii", b[pos:pos + 8])
        content = b[pos + 8:pos + 8 + 2 * words]
        pos += 8 + 2 * words
        (kind,) = struct.unpack("<i", content[:4])
        if kind != 5:
            out.append([])
            continue
        n_parts, n_points = struct.unpack("<ii", content[36:44])
        starts = list(struct.unpack(f"<{n_parts}i", content[44:44 + 4 * n_parts])) + [n_points]
        flat = struct.unpack(f"<{2 * n_points}d", content[44 + 4 * n_parts:44 + 4 * n_parts + 16 * n_points])
        pts = list(zip(flat[0::2], flat[1::2]))
        out.append([pts[starts[k]:starts[k + 1]] for k in range(n_parts)])
    return out


def _dp(pts: list[Point], tol: float) -> list[Point]:
    if len(pts) < 3:
        return pts
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    dx, dy = x1 - x0, y1 - y0
    norm = math.hypot(dx, dy)
    far, idx = -1.0, 0
    for i in range(1, len(pts) - 1):
        x, y = pts[i]
        d = abs(dy * (x - x0) - dx * (y - y0)) / norm if norm else math.hypot(x - x0, y - y0)
        if d > far:
            far, idx = d, i
    if far <= tol:
        return [pts[0], pts[-1]]
    return _dp(pts[:idx + 1], tol)[:-1] + _dp(pts[idx:], tol)


def simplify(ring: list[Point], tol: float) -> list[Point]:
    """Douglas-Peucker on a closed ring, split at its farthest point so both ends stay; at least 4 points."""
    if len(ring) <= 4:
        return list(ring)
    far = max(range(len(ring)), key=lambda i: math.dist(ring[0], ring[i]))
    out = _dp(ring[:far + 1], tol)[:-1] + _dp(ring[far:], tol)
    if len(out) >= 4:
        return out
    step = (len(ring) - 1) / 3
    return [ring[round(i * step)] for i in range(3)] + [ring[0]]


def project(lon: float, lat: float) -> tuple[float, float]:
    x = (lon - LON0) * math.cos(math.radians(LAT0)) * K
    y = (lat - LAT0) * K
    return round(x, 1) + 0.0, round(y, 1) + 0.0


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", type=Path, default=DEFAULT_SRC, help="Natural Earth admin-1 .shp (with its .dbf)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    a = ap.parse_args(argv)
    rows = read_dbf(a.src.with_suffix(".dbf"))
    shapes = read_polygons(a.src)
    govs, tunis_pts = [], []
    for row, parts in zip(rows, shapes):
        if row.get("adm0_a3") != "TUN":
            continue
        # every part is drawn as an outer ring; Tunisia's governorates have no holes (checked: no counter-clockwise rings)
        rings = [[list(project(*p)) for p in simplify(r, TOL)] for r in parts]
        govs.append({"name": row.get("name_en") or row["name"], "iso": row["iso_3166_2"], "rings": rings})
        if row["iso_3166_2"] == TUNIS:
            tunis_pts = [p for r in rings for p in r]
    if not tunis_pts:
        raise SystemExit(f"{TUNIS} not found in {a.src}")
    tunis = [round(sum(p[0] for p in tunis_pts) / len(tunis_pts), 1),
             round(sum(p[1] for p in tunis_pts) / len(tunis_pts), 1)]
    data = {"governorates": govs, "tunis": tunis, "source": "Natural Earth 1:10m admin-1, public domain"}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    print(f"{len(govs)} governorates -> {a.out} ({a.out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
