# Esempi di errori: per ogni metodo disegno qualche finestra con heel strike mancati (FN)
# e qualche falso allarme (FP).
# Uso: python scripts/07_errori.py [--config configs/50hz.yaml] [--protocollo kfold] [--esempi 3]
import argparse
import sys
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gait.baselines import sagittal_axis  # noqa: E402
from gait.experiment import cfg_path, load_config, load_montaggio_trials, load_trials  # noqa: E402
from gait.metrics import match_events  # noqa: E402

VERDE = "#1baf7a"
ROSSO = "#d63a2a"
BLU = "#2a78d6"
GRIGIO = "#52514e"

# cartella delle predizioni -> metodi che ci sono dentro
SORGENTI = {
    "baselines_{p}": ["threshold", "gyro", "cnn"],
    "snn_delta_{p}": ["snn"],
    "snn_rate_{p}": ["snn"],
}
NOMI = {
    ("baselines", "threshold"): "soglia (acc)",
    ("baselines", "gyro"): "giroscopio",
    ("baselines", "cnn"): "CNN",
    ("snn_delta", "snn"): "SNN delta",
    ("snn_rate", "snn"): "SNN rate",
}

parser = argparse.ArgumentParser()
parser.add_argument("--config", default="configs/50hz.yaml")
parser.add_argument("--protocollo", default="kfold", choices=["kfold", "speed", "montaggio"])
parser.add_argument("--esempi", type=int, default=3, help="finestre per tipo di errore (FN e FP)")
parser.add_argument("--finestra-s", type=float, default=4.0)
args = parser.parse_args()

cfg = load_config(args.config)
res = Path(cfg_path(cfg, "results"))
raw_dir = cfg_path(cfg, "raw")
proc_dir = cfg_path(cfg, "processed")

trials = load_trials(raw_dir, proc_dir, cfg)
if args.protocollo == "montaggio":
    trials += load_montaggio_trials(raw_dir, proc_dir, cfg)
by_id = {t.id: t for t in trials}

gyr_idx = [i for i in range(len(cfg["imu_cols"])) if i not in cfg["accel_idx"]]
tol = cfg["eval"]["tol_ms"] * trials[0].fs / 1000.0  # tolleranza in campioni
out = res / "errori"
out.mkdir(parents=True, exist_ok=True)


def trova_prova(nome_file):
    for tid in by_id:
        if nome_file.endswith("_" + tid):
            return tid
    return None


for src, methods in SORGENTI.items():
    folder = res / "predizioni" / src.format(p=args.protocollo)
    if not folder.exists():
        continue
    prefisso = src.split("_{")[0]

    for method in methods:
        nome = NOMI[(prefisso, method)]
        errs = {"FN": [], "FP": []}  # liste di (prova, campione)
        predizioni = {}

        for f in sorted(folder.glob(f"{method}_*_seed0_*.npy")):
            tid = trova_prova(f.stem)
            if tid is None:
                continue
            t = by_id[tid]
            pred = np.load(f)
            pairs = match_events(pred, t.events, tol)
            pred_abbinati = {p for p, _ in pairs}
            veri_abbinati = {q for _, q in pairs}
            for k, e in enumerate(t.events):
                if k not in veri_abbinati:
                    errs["FN"].append((tid, int(e)))
            for k, p in enumerate(pred):
                if k not in pred_abbinati:
                    errs["FP"].append((tid, int(p)))
            predizioni[tid] = pred

        if not predizioni:
            continue

        # scelgo a caso qualche esempio per tipo (seed fisso, cosi' le figure non cambiano)
        rng = np.random.default_rng(0)
        chosen = []
        for kind in ("FN", "FP"):
            lista = errs[kind]
            if not lista:
                continue
            idx = rng.choice(len(lista), min(args.esempi, len(lista)), replace=False)
            for i in sorted(idx):
                chosen.append((kind, lista[i]))

        if not chosen:
            print(f"{nome}: nessun errore")
            continue

        fig, axs = plt.subplots(2, len(chosen), figsize=(3.6 * len(chosen), 5), sharex="col", squeeze=False)
        for j, (kind, (tid, c)) in enumerate(chosen):
            t = by_id[tid]
            pred = predizioni[tid]
            half = int(args.finestra_s / 2 * t.fs)
            lo = max(0, c - half)
            hi = min(len(t.fsr), c + half)
            tt = np.arange(lo, hi) / t.fs

            gyr = np.asarray(t.imu, float)[:, gyr_idx]
            omega = gyr @ sagittal_axis(gyr)  # velocita' angolare sul piano sagittale

            axs[0, j].plot(tt, t.fsr[lo:hi], color=GRIGIO, lw=1)
            axs[1, j].plot(tt, omega[lo:hi], color=BLU, lw=1)
            for ax in axs[:, j]:
                for e in t.events[(t.events >= lo) & (t.events < hi)]:
                    ax.axvline(e / t.fs, color=VERDE, lw=1.5)
                for p in pred[(pred >= lo) & (pred < hi)]:
                    ax.axvline(p / t.fs, color=ROSSO, lw=1, ls="--")
                colore = ROSSO if kind == "FP" else VERDE
                ax.axvspan((c - tol) / t.fs, (c + tol) / t.fs, color=colore, alpha=0.15)

            titolo = "mancato (FN)" if kind == "FN" else "falso allarme (FP)"
            axs[0, j].set_title(f"{titolo}\n{tid}, {c / t.fs:.1f} s", fontsize=9)
            axs[1, j].set_xlabel("tempo [s]")

        axs[0, 0].set_ylabel("FSR [V]")
        axs[1, 0].set_ylabel("vel. angolare sagittale [°/s]")
        fig.suptitle(f"{nome} ({args.protocollo}): verde = heel strike vero, rosso tratteggiato = predetto; "
                     f"FN {len(errs['FN'])}, FP {len(errs['FP'])} in totale", x=0.01, ha="left", fontsize=10)
        fig.tight_layout()

        nome_file = nome.replace(" ", "_").replace("(", "").replace(")", "")
        path = out / f"{nome_file}_{args.protocollo}.png"
        fig.savefig(path, dpi=110)
        plt.close(fig)
        print(f"{nome}: FN {len(errs['FN'])}, FP {len(errs['FP'])} -> {path}")
