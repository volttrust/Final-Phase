"""Only the Kenney models the twin uses are copied into the web app, each kit with its own palette texture."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("import_kenney", ROOT / "scripts/import_kenney.py")
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)


def fake_kits(src: Path, skip: str | None = None) -> None:
    for kit, folder in m.KITS.items():
        models = src / folder / "Models" / "GLB format"
        (models / "Textures").mkdir(parents=True)
        (models / "Textures" / "colormap.png").write_bytes(b"png")
        (src / folder / "License.txt").write_text("CC0")
        for name in m.MODELS[kit]:
            if name != skip:
                (models / f"{name}.glb").write_bytes(b"glb")


def test_copies_listed_models_texture_and_licence_per_kit(tmp_path):
    fake_kits(tmp_path / "src")
    m.main(["--src", str(tmp_path / "src"), "--out", str(tmp_path / "out")])
    for kit, names in m.MODELS.items():
        got = sorted(p.stem for p in (tmp_path / "out" / kit).glob("*.glb"))
        assert got == sorted(names)
        assert (tmp_path / "out" / kit / "Textures" / "colormap.png").exists()
    assert (tmp_path / "out" / "License.txt").read_text() == "CC0"


def test_missing_model_is_named(tmp_path):
    fake_kits(tmp_path / "src", skip="road-straight")
    with pytest.raises(SystemExit, match="road-straight"):
        m.main(["--src", str(tmp_path / "src"), "--out", str(tmp_path / "out")])
