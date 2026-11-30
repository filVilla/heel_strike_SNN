import numpy as np
import torch

from gait.encoding import delta_encode
from gait.spikes import delta_spike_counts, delta_spikes, still_noise_std


def test_numpy_delta_matches_torch_encoder():
    x = np.cumsum(np.random.default_rng(0).normal(0, 1, (300, 4)), axis=0)
    up, dn = delta_spikes(x, 0.7)
    ref = delta_encode(torch.tensor(x[None], dtype=torch.float64), 0.7)[0].numpy()
    assert np.array_equal(np.concatenate([up, dn], axis=1), ref.astype(bool))


def test_counts_for_many_thresholds_match_single():
    x = np.cumsum(np.random.default_rng(1).normal(0, 1, (200, 3)), axis=0)
    thrs = np.array([[0.5, 1.0, 2.0], [3.0, 0.2, 1.0]])
    c = delta_spike_counts(x, thrs)
    for k in range(len(thrs)):
        up, dn = delta_spikes(x, thrs[k])
        assert np.array_equal(c[k].astype(bool), up | dn)


def test_still_noise_keeps_only_quiet_windows():
    fs = 50
    t = np.arange(20 * fs) / fs
    rng = np.random.default_rng(2)
    X = rng.normal(0, 0.05, (len(t), 6))
    X[:, 3:] = rng.normal(0, 1.0, (len(t), 3))
    X[t >= 10, 3:] *= 10                                   # seconda metà: in piedi ma in movimento
    sds, still = still_noise_std(t, X, [(0, 20)])
    assert still.sum() >= 8 and not still[-5:].any()
    assert np.allclose(np.median(sds[still], axis=0), [0.05] * 3 + [1.0] * 3, rtol=0.2)
