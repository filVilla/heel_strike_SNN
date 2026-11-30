# Quanti spike al secondo produce il delta encoding in appoggio e in oscillazione, al variare della soglia.
# Qui non si allenano reti, si guarda solo la codifica.
#
# Le soglie sono espresse sia in multipli della dev. std. del rumore a piede fermo sia in unita' fisiche
# (m/s², °/s). Il rumore si stima sulle pause in piedi dei CSV originali, tenendo solo le finestre in cui
# il giroscopio e' quasi fermo.
# Appoggio = tallone a terra secondo l'FSR (dal contatto al distacco del tallone), oscillazione = tutto il resto.
#
# Lo script non sceglie la soglia: produce solo grafico e tabelle in <paths.results>/delta_spike/.
# Uso: python scripts/06_delta_spike.py
import argparse
import sys
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gait.data import fit_normalizer  # noqa: E402
from gait.experiment import cfg_path, load_config, load_trials  # noqa: E402
from gait.groundtruth import contact_intervals  # noqa: E402
from gait.spikes import delta_spike_counts, still_noise_std  # noqa: E402

BLU = "#2a78d6"
ARANCIO = "#eb6834"
GRIGIO = "#52514e"

parser = argparse.ArgumentParser()
parser.add_argument("--config", default="configs/50hz.yaml")
parser.add_argument("--raw", default=None, help="default: paths.raw della config")
parser.add_argument("--processed", default=None, help="default: paths.processed della config")
parser.add_argument("--out", default=None, help="default: <paths.results>/delta_spike")
parser.add_argument("--k-min", type=float, default=0.5)
parser.add_argument("--k-max", type=float, default=1000)
parser.add_argument("--n", type=int, default=34, help="punti della griglia (log) in multipli del rumore")
parser.add_argument("--max-gyr-std", type=float, default=3.0,
                    help="finestra 'ferma' se la std del giroscopio è sotto (°/s)")
args = parser.parse_args()

cfg = load_config(args.config)
args.raw = cfg_path(cfg, "raw", args.raw)
args.processed = cfg_path(cfg, "processed", args.processed)
if args.out is None:
    args.out = str(Path(cfg_path(cfg, "results")) / "delta_spike")

g = cfg["groundtruth"]
cols = list(cfg["imu_cols"])
units = []
gyr_idx = []
for i in range(len(cols)):
    if i in cfg["accel_idx"]:
        units.append("m/s²")
    else:
        units.append("°/s")
        gyr_idx.append(i)

out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)


def intervalli_contatto(t, fsr):
    return contact_intervals(t, fsr, g["abs_threshold_v"], g["abs_peak_v"],
                             g["abs_min_contact_ms"], g["abs_merge_ms"])


# ---------------------------------------------------------------------------
# Rumore a piede fermo: uso le pause in piedi (contatti piu' lunghi di 2 s) dei CSV originali
# ---------------------------------------------------------------------------
all_sds = []
info = []
for f in sorted(Path(args.raw).glob("*.csv")):
    d = pd.read_csv(f)
    tempo = d[cfg["time_col"]]
    t = (tempo - tempo.iloc[0]).to_numpy(float) / 1000
    s, e = intervalli_contatto(t, d[cfg["fsr_col"]].to_numpy(float))

    in_piedi = []
    for inizio, fine in zip(s, e):
        if fine - inizio > 2.0:
            in_piedi.append((inizio, fine))
    if not in_piedi:
        continue

    sds, still = still_noise_std(t, d[cols].to_numpy(float), in_piedi,
                                 max_gyr_std=args.max_gyr_std, gyr_idx=gyr_idx)
    info.append(f"{f.name}: {len(sds)} finestre da 1 s in piedi, {int(still.sum())} ferme")
    all_sds.append(sds[still])

all_sds = np.concatenate(all_sds)
if len(all_sds) < 5:
    raise SystemExit("troppe poche finestre ferme per stimare il rumore")
noise = np.median(all_sds, axis=0)

# ---------------------------------------------------------------------------
# Dataset pulito (dall'inventario) e fasi del passo dall'FSR
# ---------------------------------------------------------------------------
trials = load_trials(args.raw, args.processed, cfg)
fs = trials[0].fs
_, std_glob = fit_normalizer(trials)

# soglia scritta in config (in std globali) riportata in unita' fisiche
thr_cfg = cfg["encoding"]["delta_thr"] * std_glob

ks = np.geomspace(args.k_min, args.k_max, args.n)
thrs = ks[:, None] * noise[None, :]  # forma (K, C), in unita' fisiche

# alla griglia aggiungo in fondo la soglia della config, che poi tengo separata
tutte_le_soglie = np.vstack([thrs, np.vstack([thr_cfg])])
n_k = len(ks)

rows = []
for t in trials:
    tt = np.arange(len(t.fsr)) / fs
    s, e = intervalli_contatto(tt, t.fsr)
    stance = np.zeros(len(tt), bool)
    for inizio, fine in zip(s, e):
        stance |= (tt >= inizio) & (tt < fine)

    conteggi = delta_spike_counts(t.imu, tutte_le_soglie)  # forma (K+1, T, C)

    for fase, maschera in (("appoggio", stance), ("oscillazione", ~stance)):
        n = conteggi[:, maschera, :].sum(axis=1)  # forma (K+1, C)
        durata = maschera.sum() / fs
        for j in range(n_k + 1):
            is_config = j == n_k
            for ci, col in enumerate(cols):
                if is_config:
                    k = np.nan
                    soglia = thr_cfg[ci]
                else:
                    k = ks[j]
                    soglia = thrs[j, ci]
                rows.append({
                    "prova": t.id,
                    "velocita": t.speed,
                    "fase": fase,
                    "canale": col,
                    "k": k,
                    "config": is_config,
                    "soglia": soglia,
                    "spike": int(n[j, ci]),
                    "durata_s": durata,
                })

raw = pd.DataFrame(rows)
raw.to_csv(out / "spike_per_prova.csv", index=False)

agg = raw.groupby(["config", "k", "canale", "fase"], dropna=False).agg(
    spike=("spike", "sum"),
    durata_s=("durata_s", "sum"),
    soglia=("soglia", "first"),
).reset_index()
agg["spike_al_s"] = agg["spike"] / agg["durata_s"]

# ---------------------------------------------------------------------------
# Grafico: un pannello per canale, spike/s in funzione della soglia
# ---------------------------------------------------------------------------
fig, axs = plt.subplots(2, 3, figsize=(14, 7.5), sharey=True)
for ci, (col, ax) in enumerate(zip(cols, axs.ravel())):
    for fase, colore in (("appoggio", ARANCIO), ("oscillazione", BLU)):
        d = agg[(~agg.config) & (agg.canale == col) & (agg.fase == fase)].sort_values("k")
        ax.plot(d.k, d.spike_al_s, color=colore, lw=2, label=fase)

    k_config = thr_cfg[ci] / noise[ci]
    ax.axvline(k_config, color=GRIGIO, ls="--", lw=1,
               label=f"soglia attuale in config ({cfg['encoding']['delta_thr']} std globali)")
    ax.axhline(fs, color=GRIGIO, ls=":", lw=1, label=f"massimo: 1 spike per campione ({fs:.0f}/s)")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_ylim(0.01, fs * 1.6)
    ax.set_title(f"{col}  (rumore {noise[ci]:.3g} {units[ci]})", loc="left", fontsize=10)

    # asse in alto con la soglia in unita' fisiche
    rumore = noise[ci]
    sec = ax.secondary_xaxis("top", functions=(lambda k, s=rumore: k * s, lambda v, s=rumore: v / s))
    sec.set_xlabel(f"soglia [{units[ci]}]", fontsize=8)
    sec.tick_params(labelsize=8)

    ax.grid(True, which="major", color="#e8e7e3")
    ax.spines["right"].set_visible(False)
    if ci % 3 == 0:
        ax.set_ylabel("spike al secondo (su + giù)")
    if ci >= 3:
        ax.set_xlabel("soglia [multipli della dev. std. del rumore a piede fermo]")

handles, labels = axs[0, 0].get_legend_handles_labels()
fig.legend(handles, labels, loc="lower center", ncol=4, frameon=False, fontsize=9)
fig.suptitle("Delta encoding: spike al secondo per canale, appoggio (tallone a terra sull'FSR) e oscillazione",
             x=0.01, ha="left", fontsize=11)
fig.tight_layout(rect=(0, 0.05, 1, 0.97))
fig.savefig(out / "spike_vs_soglia.png", dpi=120)
plt.close(fig)


# ---------------------------------------------------------------------------
# Tabelle riassuntive
# ---------------------------------------------------------------------------
def riga_tabella(etichetta, dati, descrivi_soglia):
    """Una riga della tabella: per ogni canale 'soglia: spike/s appoggio / spike/s oscillazione'."""
    r = {"soglia": etichetta}
    tot_app = 0.0
    tot_osc = 0.0
    for ci, col in enumerate(cols):
        d = dati[dati.canale == col].set_index("fase")
        app = d.loc["appoggio", "spike_al_s"]
        osc = d.loc["oscillazione", "spike_al_s"]
        tot_app += app
        tot_osc += osc
        r[col] = f"{descrivi_soglia(ci)}: {app:.1f} / {osc:.1f}"
    r["tutti i canali"] = f"{tot_app:.1f} / {tot_osc:.1f}"
    return r


def table(k_scelti):
    righe = []
    for k in k_scelti:
        # punto della griglia piu' vicino (in scala log)
        j = int(np.argmin(np.abs(np.log(ks / k))))
        dati = agg[(~agg.config) & (agg.k == ks[j])]
        righe.append(riga_tabella(f"{ks[j]:.3g} × rumore", dati,
                                  lambda ci: f"{thrs[j, ci]:.3g} {units[ci]}"))

    dati = agg[agg.config]
    righe.append(riga_tabella(
        f"config ({cfg['encoding']['delta_thr']} std globali)", dati,
        lambda ci: f"{thr_cfg[ci]:.3g} {units[ci]} ({thr_cfg[ci] / noise[ci]:.0f} × rumore)"))
    return pd.DataFrame(righe)


tab = table([1, 2, 3, 5, 10, 20, 50, 100, 200, 500])
agg.to_csv(out / "spike_aggregati.csv", index=False)
tab.to_csv(out / "tabella.csv", index=False)

durata_app = agg[agg.fase == "appoggio"].durata_s.iloc[0]
durata_osc = agg[agg.fase == "oscillazione"].durata_s.iloc[0]
rumore_txt = ", ".join(f"{c} {n:.3g} {u}" for c, n, u in zip(cols, noise, units))

md = [
    "# Delta encoding: spike al secondo (appoggio / oscillazione)",
    "",
    f"Dataset pulito dall'inventario: {len(trials)} prove, {fs:.0f} Hz. Appoggio = tallone a terra sull'FSR "
    f"({durata_app:.0f} s), oscillazione = il resto "
    f"({durata_osc:.0f} s). Spike = su + giù, al massimo {fs:.0f}/s per canale.",
    "",
    "Rumore a piede fermo (dev. std., mediana sulle finestre ferme da 1 s): " + rumore_txt,
    "",
]
for x in info:
    md.append(f"- {x}")
md += [
    "",
    "Ogni cella: soglia in unità fisiche: spike/s in appoggio / spike/s in oscillazione.",
    "",
    "| " + " | ".join(tab.columns) + " |",
    "|" + "---|" * len(tab.columns),
]
for r in tab.itertuples(index=False):
    md.append("| " + " | ".join(map(str, r)) + " |")
md.append("")

(out / "tabella.md").write_text("\n".join(md))
print("\n".join(md))
print(f"scritti {out}/spike_vs_soglia.png, tabella.md, tabella.csv, spike_aggregati.csv, spike_per_prova.csv")
