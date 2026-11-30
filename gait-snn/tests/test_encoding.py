import torch

from gait.encoding import delta_encode, rate_encode


def test_constant_signal_gives_no_spikes():
    assert delta_encode(torch.ones(1, 50, 3), thr=0.25).sum() == 0


def test_ramp_gives_only_up_spikes():
    x = torch.linspace(0, 5, 100)[None, :, None]
    s = delta_encode(x, thr=0.25)
    assert s.shape == (1, 100, 2)
    assert s[..., 0].sum() > 0 and s[..., 1].sum() == 0


def test_negative_ramp_gives_down_spikes():
    x = torch.linspace(0, -5, 100)[None, :, None]
    s = delta_encode(x, thr=0.25)
    assert s[..., 1].sum() > 0 and s[..., 0].sum() == 0


def test_rate_encode_is_binary_and_signed():
    g = torch.Generator().manual_seed(0)
    x = torch.full((1, 2000, 1), 3.0)
    s = rate_encode(x, scale=3.0, generator=g)
    assert set(s.unique().tolist()) <= {0.0, 1.0}
    assert s[..., 0].mean() == 1.0 and s[..., 1].sum() == 0
