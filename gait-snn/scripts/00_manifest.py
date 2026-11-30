# Crea <raw>/manifest.csv dai CSV (velocità dalla colonna stile): serve solo senza inventario, es. dati sintetici.
# Poi va riguardato a mano: use=0 esclude una prova, speed va corretto dove manca.
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gait.data import build_manifest   # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--raw", default="data/synthetic/raw")
ap.add_argument("--force", action="store_true", help="sovrascrive un manifest esistente")
a = ap.parse_args()

out = Path(a.raw) / "manifest.csv"
if out.exists() and not a.force:
    raise SystemExit(f"{out} esiste già, usa --force per rigenerarlo")
m = build_manifest(a.raw)
if m.empty:
    raise SystemExit(f"nessun CSV in {a.raw}")
m.to_csv(out, index=False)
print(m.to_string(index=False))
print(f"\nscritto {out}")
if (m["speed"] == "").any() or (m["n_styles"] != 1).any():
    print("alcune prove non hanno una velocità univoca: correggere speed a mano")
print(m.groupby("speed").size().rename("prove").to_string())
