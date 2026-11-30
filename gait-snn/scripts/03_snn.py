# SNN con snnTorch, stessi split e stessa valutazione dei baseline.
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gait.experiment import cfg_path, load_config, run_experiment   # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--config", default="configs/50hz.yaml")
ap.add_argument("--raw", default=None, help="default: paths.raw della config")
ap.add_argument("--processed", default=None, help="default: paths.processed della config")
ap.add_argument("--protocol", choices=["kfold", "speed", "montaggio"], default="kfold")
ap.add_argument("--scheme", choices=["delta", "rate"], default=None, help="sovrascrive encoding.scheme")
ap.add_argument("--seeds", nargs="+", type=int, default=None)
ap.add_argument("--epochs", type=int, default=None)
ap.add_argument("--out", default=None)
ap.add_argument("--split", default=None, help="un solo split, es. fold0 (prima prova della SNN)")
ap.add_argument("--delta-thr", type=float, default=None, help="sovrascrive encoding.delta_thr (in dev. std.)")
a = ap.parse_args()

cfg = load_config(a.config)
a.raw = cfg_path(cfg, "raw", a.raw)
a.processed = cfg_path(cfg, "processed", a.processed)
if a.scheme:
    cfg["encoding"]["scheme"] = a.scheme
if a.delta_thr is not None:
    cfg["encoding"]["delta_thr"] = a.delta_thr
if a.epochs is not None:
    cfg["training"]["epochs"] = a.epochs
scheme = cfg["encoding"]["scheme"]
out = a.out or f"{cfg_path(cfg, 'results')}/snn_{scheme}_{a.protocol}.csv"
df = run_experiment(["snn"], a.protocol, cfg, a.raw, a.processed, out, a.seeds, a.split)
df["method"] = f"snn_{scheme}"
df.to_csv(out, index=False)
print(df[df.speed == "all"][["precision", "recall", "f1", "timing_mean_ms", "timing_std_ms", "hidden_spikes_per_s", "input_spikes_per_s"]].mean().round(3))
print(f"risultati in {out}")
