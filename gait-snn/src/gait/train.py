import copy

import numpy as np
import torch
import torch.nn.functional as F

from .cnn import CNN1D
from .data import gaussian_target, random_crops
from .encoding import encode
from .snn import SpikingDetector


def make_model(kind, n_ch, cfg):
    if kind == "cnn":
        return CNN1D(n_ch, cfg["cnn"]["channels"], cfg["cnn"]["kernel"])
    if kind == "snn":
        s = cfg["snn"]
        return SpikingDetector(2 * n_ch, s["hidden"], s["beta"], s["beta_out"], s["slope"])
    raise ValueError(f"modello sconosciuto: {kind}")


def delay_samples(cfg, fs):
    # i modelli sono causali: il target è spostato avanti di questo ritardo e gli eventi predetti indietro
    return int(round(cfg["target"]["delay_ms"] * fs / 1000.0))


def _xy(trial, norm, cfg):
    mean, std = norm
    x = ((trial.imu - mean) / std).astype(np.float32)
    delay = delay_samples(cfg, trial.fs)
    y = gaussian_target(trial.events + delay, len(x), cfg["target"]["sigma_ms"] * trial.fs / 1000.0)
    return x, y


def _forward(model, kind, xb, cfg, gen):
    # ritorna logit, spike nascosti e spike in ingresso (questi due None per la CNN)
    if kind == "snn":
        inp = encode(xb, cfg["encoding"]["scheme"], cfg["encoding"], gen)
        logits, hidden = model(inp)
        return logits, hidden, inp.sum(dim=(1, 2))
    logits, _ = model(xb)
    return logits, None, None


def _loss(logits, y, alpha):
    w = 1.0 + alpha * y
    return (F.binary_cross_entropy_with_logits(logits, y, reduction="none") * w).mean()


def train_model(kind, train_trials, val_trials, norm, cfg, seed):
    tc = cfg["training"]
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    gen = torch.Generator().manual_seed(seed)
    model = make_model(kind, len(cfg["imu_cols"]), cfg)
    opt = torch.optim.Adam(model.parameters(), lr=tc["lr"])

    tr = [_xy(t, norm, cfg) for t in train_trials]
    va = [_xy(t, norm, cfg) for t in val_trials]
    # ritagli di validazione fissi, così la loss è confrontabile tra le epoche
    xv, yv = random_crops([x for x, _ in va], [y for _, y in va], tc["crop_len"], tc["n_val_crops"], np.random.default_rng(12345))
    xv, yv = torch.from_numpy(xv), torch.from_numpy(yv)

    best_loss, best_state, bad = float("inf"), None, 0
    for _ in range(tc["epochs"]):
        model.train()
        for _ in range(tc["steps_per_epoch"]):
            xb, yb = random_crops([x for x, _ in tr], [y for _, y in tr], tc["crop_len"], tc["batch_size"], rng)
            logits, _, _ = _forward(model, kind, torch.from_numpy(xb), cfg, gen)
            loss = _loss(logits, torch.from_numpy(yb), tc["pos_alpha"])
            opt.zero_grad()
            loss.backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            vl, _, _ = _forward(model, kind, xv, cfg, torch.Generator().manual_seed(999))
            val_loss = float(_loss(vl, yv, tc["pos_alpha"]))
        if val_loss < best_loss - 1e-5:
            best_loss, best_state, bad = val_loss, copy.deepcopy(model.state_dict()), 0
        else:
            bad += 1
            if bad >= tc["patience"]:
                break
    model.load_state_dict(best_state)
    model.eval()
    return model


@torch.no_grad()
def predict_trial(model, kind, trial, norm, cfg, seed=0):
    model.eval()
    x, _ = _xy(trial, norm, cfg)
    gen = torch.Generator().manual_seed(10_000 + seed)
    logits, hidden, inp = _forward(model, kind, torch.from_numpy(x)[None], cfg, gen)
    info = {}
    if hidden is not None:
        info = {"hidden_spikes_per_s": float(hidden[0]) / trial.duration_s, "input_spikes_per_s": float(inp[0]) / trial.duration_s}
    return torch.sigmoid(logits)[0].numpy(), info
