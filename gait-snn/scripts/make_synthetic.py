# Cammino sintetico a 3 velocità per provare il codice senza dati veri (usare --config configs/synthetic.yaml).
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

SPEEDS = {"slow": (0.75, 1.5), "normal": (1.0, 2.5), "fast": (1.4, 4.0)}   # (passi/s, ampiezza dell'impatto)


def make_trial(speed, dur_s, rng, fs=200, latency_s=0.015):
    cadence, amp = SPEEDS[speed]
    t = np.arange(0, dur_s, 1 / fs)
    hs = np.cumsum((1 / cadence) * (1 + 0.05 * rng.standard_normal(int(dur_s * cadence) + 3))) + 0.5
    hs = hs[hs < dur_s - 0.5]
    ax = 0.05 * rng.standard_normal(len(t)) + 0.3 * np.sin(2 * np.pi * cadence * t)
    ay = 0.05 * rng.standard_normal(len(t))
    az = 1.0 + 0.05 * rng.standard_normal(len(t))
    gx, gy, gz = (100 * np.sin(2 * np.pi * cadence * t + p) + 2 * rng.standard_normal(len(t)) for p in (0, 1, 2))
    fsr = 0.02 * rng.standard_normal(len(t))
    for h in hs:
        dt = t - h - latency_s
        m = dt >= 0
        osc = amp * np.exp(-dt[m] / 0.02) * np.sin(2 * np.pi * 25 * dt[m])
        az[m] += osc
        ax[m] += 0.5 * osc
        d = t - h
        m2 = d >= 0
        fsr[m2] += (1 - np.exp(-d[m2] / 0.01)) * np.exp(-d[m2] / 0.15)
    t_ms = t * 1000 + rng.uniform(-0.5, 0.5, len(t))          # piccolo jitter sui timestamp
    return pd.DataFrame({"t_ms": t_ms, "ax": ax, "ay": ay, "az": az, "gx": gx, "gy": gy, "gz": gz, "fsr": 800 * fsr})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/synthetic/raw")
    ap.add_argument("--trials-per-speed", type=int, default=4)
    ap.add_argument("--dur", type=float, default=40.0)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for sp in SPEEDS:
        for i in range(a.trials_per_speed):
            name = f"{sp}_{i:02d}.csv"
            make_trial(sp, a.dur, rng).to_csv(out / name, index=False)
            rows.append({"file": name, "speed": sp})
    pd.DataFrame(rows).to_csv(out / "manifest.csv", index=False)
    print(f"scritte {len(rows)} prove sintetiche in {out}")
    print("negli altri script usare --config configs/synthetic.yaml")
