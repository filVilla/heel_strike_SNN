import numpy as np

from gait.groundtruth import detect_heel_strikes_fsr, estimate_latency


def _pulses(onsets, n=4000, width=40):
    x = np.zeros(n)
    for o in onsets:
        x[o:o + width] = 1.0
    return x


def test_detects_onsets():
    onsets = [200, 500, 800, 1100]
    ev = detect_heel_strikes_fsr(_pulses(onsets), fs=200, smooth_ms=5)
    assert len(ev) == len(onsets)
    assert np.all(np.abs(ev - onsets) <= 3)


def test_refractory_removes_double_triggers():
    # due contatti ravvicinati (100 ms) entro il periodo refrattario di 300 ms -> uno solo
    ev = detect_heel_strikes_fsr(_pulses([200, 220, 800, 1100]), fs=200, smooth_ms=5)
    assert len(ev) == 3


def test_flat_signal_has_no_events():
    assert len(detect_heel_strikes_fsr(np.ones(1000), fs=200)) == 0


def test_latency_estimate():
    feat = np.zeros(2000)
    events = np.array([300, 700, 1100])
    feat[events + 3] = 1.0                              # picco IMU 3 campioni dopo l'onset FSR
    off, mad = estimate_latency([(feat, events)], fs=200, search_ms=100)
    assert off == 3 and mad == 0.0
