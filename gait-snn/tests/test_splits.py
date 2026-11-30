import numpy as np
import pytest

from gait.data import Trial
from gait.splits import hold_out_speed, kfold_by_trial


def _trials(n_per_speed=4):
    z = np.zeros(10)
    return [Trial(f"{sp}_{i}", sp, z, z[:, None], z, 200.0) for sp in ("slow", "normal", "fast") for i in range(n_per_speed)]


def test_kfold_disjoint_and_complete():
    trials = _trials()
    for s in kfold_by_trial(trials, k=4):
        a, b, c = set(s["train"]), set(s["val"]), set(s["test"])
        assert not (a & b) and not (a & c) and not (b & c)
        assert a | b | c == {t.id for t in trials}


def test_kfold_each_trial_tested_once():
    tested = [i for s in kfold_by_trial(_trials(), k=4) for i in s["test"]]
    assert sorted(tested) == sorted(t.id for t in _trials())


def test_kfold_too_many_folds():
    with pytest.raises(ValueError):
        kfold_by_trial(_trials(n_per_speed=1), k=5)


def test_holdout_speed_never_leaks():
    trials = _trials()
    by_id = {t.id: t for t in trials}
    s = hold_out_speed(trials, "fast")
    assert all(by_id[i].speed == "fast" for i in s["test"])
    assert all(by_id[i].speed != "fast" for i in s["train"] + s["val"])
    assert set(s["train"]).isdisjoint(s["val"])



def test_holdout_montaggio_only_tests_the_new_mounting():
    from gait.splits import hold_out_montaggio
    trials = _trials()
    s = hold_out_montaggio(trials, {"fast_0"})
    assert s["test"] == ["fast_0"]
    assert "fast_0" not in s["train"] + s["val"]
    assert set(s["train"]).isdisjoint(s["val"])
    assert len(s["train"]) + len(s["val"]) == len(trials) - 1
