import numpy as np
import pandas as pd

from gait.data import build_manifest, load_dataset
from gait.groundtruth import detect_contacts_abs, detect_events


def _fsr(contacts, n=1500, plateau=3.0, rise=3, width=15):
    x = np.zeros(n)
    for c in contacts:
        x[c:c + rise] = np.linspace(0, plateau, rise + 1)[1:]
        x[c + rise:c + width] = plateau
    return x


def test_abs_detects_onsets_with_interpolation():
    fs = 50.0
    ev = detect_contacts_abs(_fsr([100, 160, 220, 280]), fs)
    assert len(ev) == 4
    assert np.all(np.abs(ev - np.array([100, 160, 220, 280])) <= 1)


def test_abs_requires_peak_and_duration():
    fs = 50.0
    low = _fsr([100], plateau=1.0)                  # non arriva a 2 V: non è un contatto
    short = np.zeros(500)
    short[100] = 3.0                                # un solo campione (20 ms < 40 ms)
    assert len(detect_contacts_abs(low, fs)) == 0
    assert len(detect_contacts_abs(short, fs)) == 0


def test_abs_merges_split_contacts():
    fs = 50.0
    x = _fsr([100], width=25)
    x[110:112] = 0.2                                # la forza scende sotto soglia per 40 ms a metà appoggio
    assert len(detect_contacts_abs(x, fs)) == 1


def test_detect_events_dispatch():
    g = {"method": "absolute", "abs_threshold_v": 0.5, "abs_peak_v": 2.0, "abs_min_contact_ms": 40, "abs_merge_ms": 200}
    assert len(detect_events(_fsr([100, 200]), 50.0, g)) == 2


def _write_csv(path, n=3000, stile="normale", with_cal=True):
    t = 190000 + 20 * np.arange(n)
    d = pd.DataFrame({"tempo_ms": t, "acc_x": 0.1, "acc_y": -9.8, "acc_z": 0.2, "gyr_x": 0.0, "gyr_y": 0.0,
                      "gyr_z": 0.0, "forza_V": _fsr(range(100, n - 50, 60), n=n)})
    if with_cal:
        d["cal_gyr"] = 3
    d["stile"] = stile
    d.to_csv(path, index=False)


def test_manifest_reads_style_and_flags_old_firmware(tmp_path):
    _write_csv(tmp_path / "a.csv", stile="normale", with_cal=True)
    _write_csv(tmp_path / "b.csv", stile="veloce", with_cal=False)
    m = build_manifest(tmp_path).set_index("file")
    assert m.loc["a.csv", "speed"] == "normale" and m.loc["b.csv", "speed"] == "veloce"
    assert m.loc["a.csv", "calibration_cols"] == 1 and m.loc["b.csv", "calibration_cols"] == 0
    assert m.loc["a.csv", "median_dt_ms"] == 20.0


def test_loader_trims_start_and_respects_use_flag(tmp_path):
    _write_csv(tmp_path / "a.csv")
    _write_csv(tmp_path / "b.csv", stile="veloce")
    pd.DataFrame({"file": ["a.csv", "b.csv"], "speed": ["normale", "veloce"], "use": [1, 0]}).to_csv(tmp_path / "manifest.csv", index=False)
    cfg = {"fs_hz": 50, "time_col": "tempo_ms", "trim_start_s": 10, "fsr_col": "forza_V",
           "imu_cols": ["acc_x", "acc_y", "acc_z", "gyr_x", "gyr_y", "gyr_z"]}
    trials = load_dataset(tmp_path, cfg)
    assert [t.id for t in trials] == ["a"]                       # b escluso da use=0
    assert abs(len(trials[0].fsr) - (3000 - 500)) <= 1           # 10 s a 50 Hz = 500 campioni scartati
    assert trials[0].imu.shape[1] == 6
