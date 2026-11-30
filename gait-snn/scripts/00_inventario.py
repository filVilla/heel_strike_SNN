# Inventario dei CSV: firmware, campionamento, buchi, saturazioni, pause. Scrive data/inventario_dati.csv
# (o il file in `inventory` della config) e un grafico per file in <paths.results>/inventario/.
# Le colonne velocita, tenere ed escludi_intervalli si compilano a mano e vengono mantenute se si rilancia.
# escludi_intervalli: "38-66; 120-150", secondi dall'inizio del file (gli stessi assi dei grafici qui sotto).
import argparse
import sys
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gait.experiment import cfg_path, load_config                                         # noqa: E402
from gait.inventory import build_inventory, parse_intervals, read_inventory     # noqa: E402

BLU, ARANCIO, ACQUA, ROSSO = "#2a78d6", "#eb6834", "#1baf7a", "#c43d3d"
GRIGIO, GRIGIO_CHIARO = "#52514e", "#c3c2b7"
COLORI = {"fermo in piedi": ARANCIO, "senza contatti": BLU, "stride lungo": ACQUA, "stride corto": ROSSO}

ap = argparse.ArgumentParser()
ap.add_argument("--config", default="configs/50hz.yaml")
ap.add_argument("--raw", default=None, help="default: paths.raw della config")
ap.add_argument("--plots", default=None, help="default: <paths.results>/inventario")
a = ap.parse_args()

cfg = load_config(a.config)
a.raw = cfg_path(cfg, "raw", a.raw)
a.plots = a.plots or str(Path(cfg_path(cfg, "results")) / "inventario")
inv_path = Path(cfg["inventory"])
old = read_inventory(inv_path) if inv_path.exists() else None
inv, details = build_inventory(a.raw, cfg, old)
if inv.empty:
    raise SystemExit(f"nessun CSV in {a.raw}")
inv_path.parent.mkdir(parents=True, exist_ok=True)
inv.to_csv(inv_path, index=False)

plots = Path(a.plots)
plots.mkdir(parents=True, exist_ok=True)
trim = cfg.get("trim_start_s", 0)
for r in inv.itertuples():
    d = details[r.nome]
    t, starts = d["t"], d["starts"]
    fig, ax = plt.subplots(2, 1, figsize=(14, 5.5), sharex=True, gridspec_kw={"height_ratios": [1, 1.2]})
    for x in ax:
        x.axvspan(0, trim, color=GRIGIO_CHIARO, alpha=0.5, lw=0)
        for lo, hi in parse_intervals(r.escludi_intervalli):
            x.axvspan(lo, hi, facecolor="none", edgecolor=GRIGIO, hatch="//", lw=0)
        for lo, hi, lab in d["items"]:
            x.axvspan(lo, hi, color=COLORI.get(lab.split(", ")[0], GRIGIO), alpha=0.3, lw=0)
    ax[0].plot(t, d["fsr"], color=GRIGIO, lw=0.4)
    ax[0].plot(d["acc_sat_t"], np.full(len(d["acc_sat_t"]), d["fsr"].max() * 1.08), "|", color=ROSSO, ms=8)
    ax[0].set_ylabel("forza [V]")
    st = np.diff(starts)
    if len(st):
        med = np.median(st)
        ax[1].plot(starts[1:], st, "o", color=GRIGIO, ms=3)
        for k, ls in ((1, "-"), (0.6, ":"), (1.5, ":")):
            ax[1].axhline(k * med, color=GRIGIO, ls=ls, lw=0.8)
        ax[1].set_yscale("log")
        ax[1].set_ylim(0.3 * med, max(3 * med, st.max() * 1.3))
    ax[1].set_ylabel("stride [s]")
    ax[1].set_xlabel("tempo dall'inizio del file [s]")
    handles = [plt.Rectangle((0, 0), 1, 1, color=GRIGIO_CHIARO, alpha=0.5)]
    labels = [f"primi {trim:.0f} s scartati"]
    handles += [plt.Rectangle((0, 0), 1, 1, color=c, alpha=0.3) for c in COLORI.values()]
    labels += list(COLORI)
    handles += [plt.Rectangle((0, 0), 1, 1, facecolor="none", edgecolor=GRIGIO, hatch="//"),
                plt.Line2D([], [], color=ROSSO, marker="|", ls="none", ms=8)]
    labels += ["escludi_intervalli (inventario)", "acc saturo"]
    ax[0].legend(handles, labels, ncol=7, fontsize=8, loc="lower left", bbox_to_anchor=(0, 1.02), frameon=False)
    ax[0].set_title(f"{r.nome} — firmware {r.firmware_stimato.split(' ')[0]}, {r.durata_s:.0f} s, "
                    f"{len(starts)} contatti", loc="left", fontsize=10, pad=24)
    for x in ax:
        x.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(plots / f"{Path(r.nome).stem}.png", dpi=110)
    plt.close(fig)

print(inv[["nome", "firmware_stimato", "fs_media", "durata_s", "n_buchi"]].to_string(index=False))
for r in inv.itertuples():
    print(f"\n{r.nome}\n  sospetti: {r.intervalli_sospetti or '-'}\n  note: {r.note}")
print(f"\nscritto {inv_path}, grafici in {plots}/")
