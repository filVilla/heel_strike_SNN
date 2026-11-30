import numpy as np
import pandas as pd
import pytest

from gait.data import Trial, load_dataset
from gait.inventory import build_inventory, keep_flag, parse_intervals
from gait.splits import kfold_by_trial

from test_adapt import _write_csv

CFG = {"fs_hz": 50, "time_col": "tempo_ms", "trim_start_s": 10, "fsr_col": "forza_V", "min_segment_s": 5,
       "imu_cols": ["acc_x", "acc_y", "acc_z", "gyr_x", "gyr_y", "gyr_z"], "accel_idx": [0, 1, 2],
       "groundtruth": {"abs_threshold_v": 0.5, "abs_peak_v": 2.0, "abs_min_contact_ms": 40, "abs_merge_ms": 200}}


def test_parse_intervals():
    assert parse_intervals("") == []
    assert parse_intervals("38-66; 120.5-150") == [(38.0, 66.0), (120.5, 150.0)]
    with pytest.raises(ValueError):
        parse_intervals("66-38")


def test_keep_flag():
    assert keep_flag("sì") and keep_flag("") and not keep_flag("no")
    with pytest.raises(ValueError):
        keep_flag("forse")


def test_inventory_keeps_manual_columns(tmp_path):
    _write_csv(tmp_path / "a.csv")
    _write_csv(tmp_path / "b.csv", stile="veloce", with_cal=False)
    inv, _ = build_inventory(tmp_path, CFG)
    inv = inv.set_index("nome")
    assert inv.loc["a.csv", "firmware_stimato"].startswith("nuovo")
    assert "solo acc, gyr e forza" in inv.loc["b.csv", "firmware_stimato"]   # senza angoli né calibrazione
    assert inv.loc["a.csv", "fs_media"] == 50.0 and inv.loc["a.csv", "n_buchi"] == 0
    old = inv.reset_index()
    old.loc[old.nome == "a.csv", ["tenere", "escludi_intervalli"]] = ["no", "20-30"]
    inv2, _ = build_inventory(tmp_path, CFG, old)
    assert inv2.set_index("nome").loc["a.csv", "escludi_intervalli"] == "20-30"


def test_exclusions_split_trial_and_folds_keep_file_together(tmp_path):
    _write_csv(tmp_path / "a.csv")                                   # 60 s
    _write_csv(tmp_path / "b.csv", stile="veloce")
    inv, _ = build_inventory(tmp_path, CFG)
    inv.loc[inv.nome == "a.csv", "escludi_intervalli"] = "25-35"
    inv.loc[inv.nome == "b.csv", "tenere"] = "no"
    inv.to_csv(tmp_path / "inv.csv", index=False)
    trials = load_dataset(tmp_path, {**CFG, "inventory": str(tmp_path / "inv.csv")})
    assert [t.id for t in trials] == ["a_seg0", "a_seg1"]           # 10-25 s e 35-60 s, b escluso
    assert {t.group for t in trials} == {"a"}
    assert abs(trials[0].duration_s - 15) < 0.1 and abs(trials[1].t0_s - 35) < 0.1

    z = np.zeros(10)
    many = [Trial(f"f{i}_seg{k}", "normale", z, z[:, None], z, 50.0, source=f"f{i}") for i in range(4) for k in range(2)]
    for s in kfold_by_trial(many, k=4):
        for part in ("train", "val", "test"):
            others = set(s["train"] + s["val"] + s["test"]) - set(s[part])
            assert not {i.split("_")[0] for i in s[part]} & {i.split("_")[0] for i in others}
