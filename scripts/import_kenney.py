"""Copy the Kenney City Kit models the twin uses (CC0) into web/public/models/kenney/<kit>/.

Each kit keeps its own Textures/colormap.png: the GLBs point to it relatively and the kits' palettes differ.
Keep the downloaded kits outside the repo.
"""
import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SRC = Path("C:/Users/hayou/Bureau/EnergyMind/assets3d/kenney")
DEFAULT_OUT = ROOT / "web/public/models/kenney"
KITS = {
    "suburban": "kenney_city-kit-suburban_20",
    "roads": "kenney_city-kit-roads",
    "commercial": "kenney_city-kit-commercial_2.1",
}
MODELS = {
    "suburban": [f"building-type-{c}" for c in "acdfhjlnqt"] + ["tree-small"],
    "roads": ["road-straight", "road-crossroad", "road-intersection", "road-end-round",
              "light-square", "light-curved", "electricity-pole", "electricity-wires"],
    "commercial": ["building-a", "building-c", "building-e", "low-detail-building-a", "low-detail-building-b"],
}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", type=Path, default=DEFAULT_SRC)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    a = ap.parse_args(argv)
    missing = [f"{KITS[k]}/{n}.glb" for k, names in MODELS.items() for n in names
               if not (a.src / KITS[k] / "Models" / "GLB format" / f"{n}.glb").exists()]
    if missing:
        raise SystemExit("missing Kenney models: " + ", ".join(missing))
    for kit, names in MODELS.items():
        src = a.src / KITS[kit] / "Models" / "GLB format"
        dst = a.out / kit
        (dst / "Textures").mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / "Textures" / "colormap.png", dst / "Textures" / "colormap.png")
        for n in names:
            shutil.copy2(src / f"{n}.glb", dst / f"{n}.glb")
    shutil.copy2(a.src / KITS["suburban"] / "License.txt", a.out / "License.txt")
    size = sum(p.stat().st_size for p in a.out.rglob("*") if p.is_file())
    print(f"{sum(map(len, MODELS.values()))} models -> {a.out} ({size // 1024} KB)")


if __name__ == "__main__":
    main()
