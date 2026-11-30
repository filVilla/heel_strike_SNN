import numpy as np

from gait.metrics import aggregate, event_metrics, match_events


def test_perfect_match():
    m = event_metrics([100, 300, 500], [100, 300, 500], fs=200, tol_ms=30)
    assert (m["tp"], m["fp"], m["fn"]) == (3, 0, 0)
    assert np.allclose(m["timing_errors_ms"], 0)


def test_tolerance_boundary():
    # a 200 Hz 30 ms sono 6 campioni
    assert event_metrics([106], [100], 200, 30)["tp"] == 1
    assert event_metrics([107], [100], 200, 30)["tp"] == 0


def test_one_to_one_matching():
    # due predizioni vicine allo stesso evento vero: una sola è TP, l'altra FP
    m = event_metrics([100, 103], [101], 200, 30)
    assert (m["tp"], m["fp"], m["fn"]) == (1, 1, 0)


def test_empty_cases():
    assert event_metrics([], [10, 20], 200, 30)["fn"] == 2
    assert event_metrics([10, 20], [], 200, 30)["fp"] == 2
    assert match_events([], [], 5) == []


def test_timing_sign_and_aggregate():
    m = event_metrics([104], [100], 200, 30)           # predetto in ritardo di 4 campioni = 20 ms
    assert np.isclose(m["timing_errors_ms"][0], 20.0)
    agg = aggregate([m, event_metrics([], [50], 200, 30)])
    assert (agg["tp"], agg["fp"], agg["fn"]) == (1, 0, 1)
    assert np.isclose(agg["f1"], 2 / 3)

