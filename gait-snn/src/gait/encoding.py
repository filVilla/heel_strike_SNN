import torch


def delta_encode(x, thr):
    # x: (B, T, C) -> (B, T, 2C), canali "su" poi "giù". Il riferimento segue il segnale a passi di thr
    B, T, C = x.shape
    ref = x[:, 0, :].clone()
    up = torch.zeros(B, T, C, dtype=x.dtype, device=x.device)
    dn = torch.zeros_like(up)
    for t in range(1, T):
        d = x[:, t, :] - ref
        u = (d >= thr).to(x.dtype)
        n = (d <= -thr).to(x.dtype)
        ref = ref + thr * (u - n)
        up[:, t, :], dn[:, t, :] = u, n
    return torch.cat([up, dn], dim=-1)


def rate_encode(x, scale, generator=None):
    # probabilità di spike = |x| / scale (max 1), un canale per segno
    p = torch.cat([torch.clamp(x / scale, 0, 1), torch.clamp(-x / scale, 0, 1)], dim=-1)
    r = torch.rand(p.shape, generator=generator).to(p.device)
    return (r < p).to(x.dtype)


def encode(x, scheme, enc_cfg, generator=None):
    if scheme == "delta":
        return delta_encode(x, enc_cfg["delta_thr"])
    if scheme == "rate":
        return rate_encode(x, enc_cfg["rate_scale"], generator)
    raise ValueError(f"encoding sconosciuto: {scheme}")
