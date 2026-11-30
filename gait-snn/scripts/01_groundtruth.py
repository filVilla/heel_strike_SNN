# Eventi dall'FSR, controllo degli stride e grafici in <paths.processed>/qc/ (da guardare prima di andare avanti).
# Per correggere a mano: copiare events_auto/<id>.npy in events_manual/ e modificare gli indici.
import argparse
import sys
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gait.data import load_dataset                                            # noqa: E402
from gait.experiment import cfg_path, load_config                                       # noqa: E402
from gait.groundtruth import accel_feature, detect_events, estimate_latency   # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--config", default="configs/50hz.yaml")
ap.add_argument("--raw", default=None, help="default: paths.raw della config")
ap.add_argument("--out", default=None, help="default: paths.processed della config")
ap.add_argument("--qc-seconds", type=float, default=12.0)
a = ap.parse_args()

cfg = load_config(a.config)
a.raw = cfg_path(cfg, "raw", a.raw)
a.out = cfg_path(cfg, "processed", a.out)
g = cfg["groundtruth"]
out = Path(a.out)
for d in ("events_auto", "events_manual", "qc"):
    (out / d).mkdir(parents=True, exist_ok=True)

rows, by_speed = [], {}
for t in load_dataset(a.raw, cfg):
    ev = detect_events(t.fsr, t.fs, g)
    np.save(out / "events_auto" / f"{t.id}.npy", ev)
    manual = (out / "events_manual" / f"{t.id}.npy").exists()
    if manual:
        ev = np.load(out / "events_manual" / f"{t.id}.npy").astype(int)
    feat = accel_feature(t.imu, t.fs, cfg["accel_idx"])
    by_speed.setdefault(t.speed, []).append((feat, ev))
    iv = np.diff(ev) / t.fs
    med = np.median(iv) if len(iv) else np.nan
    odd = int(((iv < 0.6 * med) | (iv > 1.5 * med)).sum()) if len(iv) else 0
    rows.append({"trial": t.id, "speed": t.speed, "min": round(t.duration_s / 60, 1), "n_events": len(ev),
                 "stride_med_s": round(med, 3), "stride_max_s": round(iv.max(), 1) if len(iv) else np.nan,
                 "n_stride_anomali": odd, "cv_%": round(100 * iv.std() / iv.mean(), 1) if len(iv) > 1 else np.nan,
                 "manuale": manual})

    wins = [(0, int(a.qc_seconds * t.fs), "inizio")]
    if odd:
        k = int(np.argmax(iv))
        wins.append((max(0, ev[k] - int(3 * t.fs)), min(len(t.fsr), ev[k + 1] + int(3 * t.fs)), "stride più lungo"))
    fig, axs = plt.subplots(2, len(wins), figsize=(11 * len(wins) / 1.3, 5), sharex="col", squeeze=False)
    for j, (lo, hi, name) in enumerate(wins):
        tt = np.arange(lo, hi) / t.fs
        axs[0, j].plot(tt, t.fsr[lo:hi], lw=0.8)
        axs[0, j].set_ylabel("FSR")
        axs[1, j].plot(tt, feat[lo:hi], lw=0.8)
        axs[1, j].set_ylabel("accelerazione")
        axs[1, j].set_xlabel("tempo [s]")
        axs[0, j].set_title(name)
        for e in ev[(ev >= lo) & (ev < hi)]:
            for x in axs[:, j]:
                x.axvline(e / t.fs, color="r", lw=0.8, alpha=0.7)
    fig.suptitle(f"{t.id} ({t.speed})")
    fig.tight_layout()
    fig.savefig(out / "qc" / f"{t.id}.png", dpi=110)
    plt.close(fig)

summary = pd.DataFrame(rows)
summary.to_csv(out / "groundtruth_summary.csv", index=False)
print(summary.to_string(index=False))
print("\nstride anomali = più corti di 0.6x o più lunghi di 1.5x il mediano")
print("\nlatenza onset FSR -> picco accelerazione (solo indicativa):")
for sp, pairs in by_speed.items():
    off, mad = estimate_latency(pairs, cfg["fs_hz"], g["latency_search_ms"])
    print(f"  {sp:>8}: {off * 1000.0 / cfg['fs_hz']:6.1f} ms (MAD {mad:.1f} ms)")
