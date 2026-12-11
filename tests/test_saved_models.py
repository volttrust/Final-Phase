import joblib
import pandas as pd
import pytest

from volttrust.detect import run


@pytest.mark.slow
def test_saved_models_give_the_same_alerts(small_dir, tmp_path):
    models = tmp_path / "models"
    run.main(["--data", str(small_dir), "--out", str(tmp_path / "fit"), "--save-models", str(models)])
    saved = joblib.load(models / "isolation_forest.joblib")
    assert {"model", "threshold", "background", "features", "sklearn_version"} <= set(saved)
    assert (models / "confidence_by_rule.json").exists() and (models / "physics_fits.json").exists()

    run.main(["--data", str(small_dir), "--out", str(tmp_path / "load"), "--models", str(models)])
    cols = ["asset", "rule", "verdict", "t_start", "t_end", "confidence"]
    fit = pd.read_csv(tmp_path / "fit" / "alerts.csv")[cols]
    load = pd.read_csv(tmp_path / "load" / "alerts.csv")[cols]
    pd.testing.assert_frame_equal(fit, load)
