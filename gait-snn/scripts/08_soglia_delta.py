# Scelta della soglia per la codifica delta.
# Per ogni soglia alleno una SNN (delta) su un solo split e un solo seed e confronto i risultati sul
# VALIDATION (il test non lo guardo). Vince la soglia con la F1 di validation piu' alta; se ci sono soglie
# entro --margine dalla migliore, tra queste prendo quella con meno spike in ingresso.
#
# Scrive <results>/soglia_delta/scelta_soglia.csv e .md.
# La soglia scelta va poi copiata a mano in encoding.delta_thr nella config.
import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gait.experiment import cfg_path, load_config, run_experiment  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--config", default="configs/50hz.yaml")
parser.add_argument("--soglie", nargs="+", type=float, default=[0.25, 0.5, 1.0, 2.0])
parser.add_argument("--split", default="fold0")
parser.add_argument("--seed", type=int, default=0)
parser.add_argument("--epochs", type=int, default=None)
parser.add_argument("--margine", type=float, default=0.01, help="F1 entro questo margine dalla migliore = pari")
args = parser.parse_args()

cfg = load_config(args.config)
raw = cfg_path(cfg, "raw", None)
processed = cfg_path(cfg, "processed", None)
out_dir = Path(cfg_path(cfg, "results", None)) / "soglia_delta"
out_dir.mkdir(parents=True, exist_ok=True)

cfg["encoding"]["scheme"] = "delta"
if args.epochs is not None:
    cfg["training"]["epochs"] = args.epochs

righe = []
for thr in args.soglie:
    cfg["encoding"]["delta_thr"] = thr
    csv_out = out_dir / f"thr_{thr:g}.csv"
    df = run_experiment(["snn"], "kfold", cfg, raw, processed, csv_out, [args.seed], args.split)
    r = df[df.speed == "all"].iloc[0]
    righe.append({
        "soglia": thr,
        "val_f1": r.val_f1,
        "val_spike_ingresso_s": r.val_input_spikes_per_s,
        "val_spike_nascosti_s": r.val_hidden_spikes_per_s,
        "test_f1": r.f1,
        "test_precision": r.precision,
        "test_recall": r.recall,
    })
    print(f"soglia {thr:g}: F1 validation {r.val_f1:.3f}, spike in ingresso {r.val_input_spikes_per_s:.0f}/s",
          flush=True)

t = pd.DataFrame(righe)

# soglie "pari merito" con la migliore, poi quella con meno spike
migliore = t.val_f1.max()
pari = t[t.val_f1 >= migliore - args.margine]
scelta = pari.sort_values("val_spike_ingresso_s").iloc[0]
t["scelta"] = t.soglia == scelta.soglia
t.to_csv(out_dir / "scelta_soglia.csv", index=False)

md = [
    "# Scelta della soglia del delta encoding",
    "",
    f"SNN (delta encoding) su {args.split}, seed {args.seed}, una soglia per prova (in dev. std. del segnale "
    f"normalizzato). Il confronto e' sulla **validation** di {args.split}; il test non entra nella scelta ed e' "
    f"riportato solo per informazione.",
    "",
    "| soglia | F1 validation | spike in ingresso/s (val) | spike nascosti/s (val) | F1 test (solo info) |",
    "|---|---|---|---|---|",
]
for _, r in t.iterrows():
    if r.scelta:
        s = f"**{r.soglia:g}**"
    else:
        s = f"{r.soglia:g}"
    md.append(f"| {s} | {r.val_f1:.2f} | {r.val_spike_ingresso_s:.0f} | {r.val_spike_nascosti_s:.0f} "
              f"| {r.test_f1:.2f} |")

md.append("")
md.append(f"Regola: F1 di validation piu' alta; tra le soglie entro {args.margine:g} dalla migliore, "
          f"quella con meno spike in ingresso.")
md.append(f"Scelta: **{scelta.soglia:g}** (F1 validation {scelta.val_f1:.2f}, "
          f"{scelta.val_spike_ingresso_s:.0f} spike in ingresso/s). "
          f"Va scritta in `encoding.delta_thr` di `{args.config}`.")

(out_dir / "scelta_soglia.md").write_text("\n".join(md) + "\n")
print("\n".join(md))
