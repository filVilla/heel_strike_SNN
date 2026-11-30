# Tabella con la F1 sugli heel strike di soglia (acc), baseline del giroscopio e CNN,
# sia per ogni fold che aggregata. In fondo c'e' anche il confronto tra i canali della CNN (k-fold).
#
# Input:  <paths.results>/baselines_<protocollo>.csv e <paths.results>/canali/  (da 02_baselines.py)
# Output: <paths.results>/tabella/tabella_f1.csv e tabella_f1.md
#
# Uso: python scripts/05_tabella_f1.py [--config configs/50hz.yaml]
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gait.experiment import cfg_path, load_config  # noqa: E402
from gait.metrics import prf  # noqa: E402

METODI = {
    "threshold": "soglia (acc)",
    "gyro": "baseline giroscopio",
    "cnn": "CNN",
}
PROTOCOLLI = {
    "kfold": "k-fold per prova",
    "speed": "addestrata su una velocità, testata sull'altra",
    "montaggio": "addestrata sulle prove buone, testata sulla prova con montaggio diverso",
}
CANALI = {
    "cnn": "CNN, tutti e sei i canali",
    "cnn_acc": "CNN, solo accelerometro",
    "cnn_gyr": "CNN, solo giroscopio",
}

parser = argparse.ArgumentParser()
parser.add_argument("--config", default="configs/50hz.yaml")
args = parser.parse_args()

cfg = load_config(args.config)
res = Path(cfg_path(cfg, "results"))
out = res / "tabella"
out.mkdir(parents=True, exist_ok=True)


def pooled(rows):
    """Somma TP, FP e FN (sui fold e, per la CNN, anche sui seed) e calcola precision/recall/F1.
    Media e dev. std. del timing vengono ricombinate pesando ogni riga con il suo numero di TP."""
    tp = int(rows["tp"].sum())
    fp = int(rows["fp"].sum())
    fn = int(rows["fn"].sum())
    p, r, f1 = prf(tp, fp, fn)

    w = rows["tp"].to_numpy(float)
    m = rows["timing_mean_ms"].to_numpy(float)
    s = rows["timing_std_ms"].to_numpy(float)
    ok = w > 0
    if ok.any():
        mean = float(np.sum(w[ok] * m[ok]) / w[ok].sum())
        var = np.sum(w[ok] * (s[ok] ** 2 + m[ok] ** 2)) / w[ok].sum() - mean ** 2
        std = float(np.sqrt(max(var, 0)))
    else:
        mean = np.nan
        std = np.nan
    return {"precision": p, "recall": r, "f1": f1, "timing_mean_ms": mean, "timing_std_ms": std}


rows = []
for proto in PROTOCOLLI:
    f = res / f"baselines_{proto}.csv"
    if not f.exists():
        continue
    df = pd.read_csv(f)
    df = df[df.speed == "all"]

    for method, nome in METODI.items():
        d = df[df.method == method]
        if d.empty:
            continue

        f1_split = []
        for split, ds in d.groupby("split", sort=False):
            riga = pooled(ds)
            rows.append({"protocollo": proto, "metodo": nome, "split": split, **riga})
            f1_split.append(riga["f1"])

        rows.append({"protocollo": proto, "metodo": nome, "split": "aggregato", **pooled(d),
                     "f1_media_split": float(np.mean(f1_split)),
                     "f1_std_split": float(np.std(f1_split))})

# confronto tra i canali della CNN (solo k-fold)
canali = []
file_canali = [res / "baselines_kfold.csv"] + sorted((res / "canali").glob("cnn_*_kfold.csv"))
for f in file_canali:
    if not f.exists():
        continue
    d = pd.read_csv(f)
    d = d[(d.speed == "all") & d.method.isin(list(CANALI))]
    for method, dm in d.groupby("method"):
        canali.append({"protocollo": "canali", "metodo": CANALI[method], "split": "aggregato", **pooled(dm)})
rows += canali

if not rows:
    raise SystemExit(f"nessun baselines_*.csv in {res}: lanciare prima 02_baselines.py")

tab = pd.DataFrame(rows)
tab.to_csv(out / "tabella_f1.csv", index=False)

# --- versione markdown ---
n_seed = len(cfg["training"]["seeds"])
md = [
    "# Tabella F1 sugli heel strike",
    "",
    f"Tolleranza ±{cfg['eval']['tol_ms']} ms. Soglia e giroscopio tarati sul train di ogni split; CNN con "
    f"{n_seed} seed. Aggregato = TP, FP, FN sommati su tutti gli split (e i seed).",
    "Timing = istante predetto − istante vero (ms, positivo = in ritardo), media ± dev. std.",
    "",
]

for proto, t in tab[tab.protocollo != "canali"].groupby("protocollo", sort=False):
    # split nell'ordine in cui compaiono, senza duplicati
    splits = []
    for s in t.split:
        if s != "aggregato" and s not in splits:
            splits.append(s)

    intestazione = "| metodo | precision | recall | F1 | F1 per split (media ± dev. std.) | timing [ms] | "
    intestazione += " | ".join(f"F1 {s}" for s in splits) + " |"
    md.append(f"## {PROTOCOLLI[proto]}")
    md.append("")
    md.append(intestazione)
    md.append("|---|---|---|---|---|---|" + "---|" * len(splits))

    for nome in METODI.values():
        tm = t[t.metodo == nome]
        if tm.empty:
            continue
        r = tm[tm.split == "aggregato"].iloc[0]
        f1_per_split = [f"{tm[tm.split == s].f1.iloc[0]:.2f}" for s in splits]
        riga = (f"| {nome} | {r.precision:.2f} | {r.recall:.2f} | **{r.f1:.2f}** "
                f"| {r.f1_media_split:.2f} ± {r.f1_std_split:.2f} "
                f"| {r.timing_mean_ms:+.1f} ± {r.timing_std_ms:.1f} | ")
        md.append(riga + " | ".join(f1_per_split) + " |")
    md.append("")

if canali:
    md.append("## Confronto tra canali della CNN (k-fold per prova)")
    md.append("")
    md.append("| ingressi | precision | recall | F1 | timing [ms] |")
    md.append("|---|---|---|---|---|")
    for nome in CANALI.values():
        trovati = [c for c in canali if c["metodo"] == nome]
        if not trovati:
            continue
        r = trovati[0]
        md.append(f"| {nome} | {r['precision']:.2f} | {r['recall']:.2f} | **{r['f1']:.2f}** "
                  f"| {r['timing_mean_ms']:+.1f} ± {r['timing_std_ms']:.1f} |")
    md.append("")

(out / "tabella_f1.md").write_text("\n".join(md))
print("\n".join(md))
print(f"scritti {out / 'tabella_f1.csv'} e {out / 'tabella_f1.md'}")
