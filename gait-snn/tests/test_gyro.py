import numpy as np

from gait.baselines import GyroDetector, gyro_events
from gait.data import Trial

CFG = {"imu_cols": ["ax", "ay", "az", "gx", "gy", "gz"], "accel_idx": [0, 1, 2],
       "eval": {"tol_ms": 30, "refractory_ms": 300}}


def _dip(ph, centre, width):
    d = (ph - centre + 0.5) % 1.0 - 0.5          # distanza circolare nella fase del ciclo
    return np.exp(-0.5 * (d / width) ** 2)


def _trial(i, fs=100.0, n_strides=40, stride_s=1.1, flip=False):
    # omega: minimo a 0.55 del ciclo (toe-off), picco di metà oscillazione a 0.75, minimo a 0.0 (heel strike)
    n = int(n_strides * stride_s * fs)
    t = np.arange(n) / fs
    ph = (t / stride_s) % 1.0
    w = 300 * _dip(ph, 0.75, 0.06) - 80 * _dip(ph, 0.55, 0.04) - 120 * _dip(ph, 0.0, 0.03)
    axis = np.array([0.2, 0.9, 0.3]) / np.linalg.norm([0.2, 0.9, 0.3])
    gyr = np.outer(w, axis) + np.random.default_rng(i).normal(0, 2, (n, 3))
    if flip:
        gyr = -gyr                                 # sensore montato al contrario
    imu = np.concatenate([np.zeros((n, 3)), gyr], axis=1).astype(np.float32)
    # come nei dati veri: il contatto sull'FSR arriva ~90 ms prima del minimo di omega (0.92 del ciclo)
    hs = np.round((np.arange(n_strides) + 0.92) * stride_s * fs).astype(int)
    tr = Trial(f"t{i}", "normale", t * 1000, imu, np.zeros(n, np.float32), fs)
    tr.events = hs[hs < n]
    return tr


def test_gyro_events_finds_minima_around_peaks():
    tr = _trial(0)
    w = tr.imu[:, 3:] @ (np.array([0.2, 0.9, 0.3]) / np.linalg.norm([0.2, 0.9, 0.3]))
    hs, to, peaks = gyro_events(w.astype(float), tr.fs, 150, 0.6, 0.5)
    assert len(peaks) == 40 and len(hs) >= 39 and len(to) >= 39


def test_fit_predict_recovers_events_and_offsets():
    det = GyroDetector({**CFG, "gyro": {"cutoff_hz": [10]}}).fit([_trial(i) for i in range(3)])
    te = _trial(9)
    hs = det.predict(te)
    assert abs(det.offset_hs - 9) <= 1     # 88 ms, stimato sul train
    assert np.mean(np.min(np.abs(hs[:, None] - te.events[None]), axis=1) <= 2) > 0.95


def test_segno_handles_sensor_mounted_reversed():
    det = GyroDetector({**CFG, "gyro": {"cutoff_hz": [10]}}).fit([_trial(i) for i in range(3)])
    normal, reversed_ = _trial(9), _trial(9, flip=True)
    assert det.omega(reversed_).max() < 150                                  # i picchi ora sono negativi
    det.p["segno"] = -1
    hs_rev = det.predict(reversed_)
    det.p["segno"] = 1
    assert np.array_equal(hs_rev, det.predict(normal))
