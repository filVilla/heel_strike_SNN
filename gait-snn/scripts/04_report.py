# Tabella finale: F1 sugli heel strike, errori di timing e spike al secondo (media ± dev. std. su fold e seed).
import argparse
from pathlib import Path

import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--results", default="results/50hz", help="cartella dei risultati, es. results/100hz")
a = ap.parse_args()
res = Path(a.results)

frames = [pd.read_csv(f) for f in sorted(res.glob("*.csv"))]
if not frames:
    raise SystemExit(f"nessun CSV in {res}: lanciare prima gli script 02 e 03")
df = pd.concat(frames, ignore_index=True)


def pm(v, sd):
    return f"{v:.2f}" if pd.isna(sd) else f"{v:.2f} ± {sd:.2f}"


lines = []
for proto, d in df.groupby("protocol"):
    g = d.groupby(["method", "speed"])
    mean = g[["precision", "recall", "f1", "timing_mean_ms", "timing_std_ms", "hidden_spikes_per_s"]].mean()
    std = g[["precision", "recall", "f1"]].std()
    lines += [f"## {proto}", "",
              "| metodo | velocità | precision | recall | F1 | errore timing medio [ms] | dev. std. timing [ms] | spike nascosti/s |",
              "|---|---|---|---|---|---|---|---|"]
    for (m, sp), r in mean.iterrows():
        s = std.loc[(m, sp)]
        spk = "-" if pd.isna(r.hidden_spikes_per_s) else f"{r.hidden_spikes_per_s:.0f}"
        lines.append(f"| {m} | {sp} | {pm(r.precision, s.precision)} | {pm(r.recall, s.recall)} | "
                     f"{pm(r.f1, s.f1)} | {r.timing_mean_ms:.1f} | {r.timing_std_ms:.1f} | {spk} |")
    lines.append("")

(res / "summary.md").write_text("\n".join(lines))
print("\n".join(lines))
