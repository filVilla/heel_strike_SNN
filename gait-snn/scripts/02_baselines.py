# Baseline: soglia sull'accelerazione, giroscopio sagittale e CNN 1D.
# Con --canali acc|gyr la CNN usa solo l'accelerometro o solo il giroscopio (confronto tra canali); i risultati vanno
# in <paths.results>/canali/, così non si mescolano con quelli a sei canali.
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
ap.add_argument("--methods", nargs="+", default=["threshold", "gyro", "cnn"], choices=["threshold", "gyro", "cnn"])
ap.add_argument("--seeds", nargs="+", type=int, default=None)
ap.add_argument("--epochs", type=int, default=None)
ap.add_argument("--out", default=None)
ap.add_argument("--canali", choices=["tutti", "acc", "gyr"], default="tutti", help="ingressi della CNN (default: tutti e sei)")
a = ap.parse_args()

cfg = load_config(a.config)
a.raw = cfg_path(cfg, "raw", a.raw)
a.processed = cfg_path(cfg, "processed", a.processed)
if a.epochs is not None:
    cfg["training"]["epochs"] = a.epochs
if a.canali != "tutti":
    if a.methods != ["cnn"]:
        raise SystemExit("--canali acc|gyr vale solo con --methods cnn")
    acc = [cfg["imu_cols"][i] for i in cfg["accel_idx"]]
    cfg["imu_cols"] = acc if a.canali == "acc" else [c for c in cfg["imu_cols"] if c not in acc]
    cfg["accel_idx"] = [0, 1, 2] if a.canali == "acc" else []
    out = a.out or f"{cfg_path(cfg, 'results')}/canali/cnn_{a.canali}_{a.protocol}.csv"
else:
    out = a.out or f"{cfg_path(cfg, 'results')}/baselines_{a.protocol}.csv"
df = run_experiment(a.methods, a.protocol, cfg, a.raw, a.processed, out, a.seeds)
if a.canali != "tutti":
    df["method"] = f"cnn_{a.canali}"
    df.to_csv(out, index=False)
print(df[df.speed == "all"].groupby("method")[["precision", "recall", "f1", "timing_mean_ms", "timing_std_ms"]].mean().round(3))
print(f"risultati in {out}")
