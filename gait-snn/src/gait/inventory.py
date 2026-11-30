# Inventario dei CSV della cavigliera: campionamento, saturazioni, pause e firmware.
# Il CSV prodotto ha tre colonne compilate a mano (velocita, tenere, escludi_intervalli) che vengono
# conservate quando l'inventario si rigenera e lette da data.load_dataset().
from pathlib import Path

import numpy as np
import pandas as pd

from .groundtruth import contact_intervals

MANUAL_COLS = ["velocita", "tenere", "escludi_intervalli"]
AUTO_COLS = ["nome", "firmware_stimato", "fs_media", "durata_s", "n_buchi", "intervalli_sospetti", "note"]
COLUMNS = AUTO_COLS + MANUAL_COLS

DEFAULTS = {
    "gap_factor": 1.5,          # buco = dt > gap_factor * dt mediano
    "acc_full_scale": 39.2,     # BNO055 a ±4 g, m/s²
    "gyr_full_scale": 2000.0,   # BNO055 a ±2000 °/s
    "sat_fraction": 0.99,       # saturo = |x| >= sat_fraction * fondo scala
    "standing_s": 2.0,          # contatto più lungo di così = fermo in piedi
    "no_contact_s": 2.5,        # senza contatti per più di così = piede fermo sollevato / FSR muta
    "stride_short": 0.6,        # stride anomali rispetto al mediano, come verifica.py
    "stride_long": 1.5,
    "merge_s": 1.0,             # intervalli sospetti vicini meno di così vengono uniti
}


def parse_intervals(text):
    # "38-66; 120.5-150" -> [(38.0, 66.0), (120.5, 150.0)], secondi dall'inizio del file
    if text is None or (isinstance(text, float) and np.isnan(text)) or not str(text).strip():
        return []
    out = []
    for part in str(text).replace(",", ";").split(";"):
        part = part.strip()
        if not part:
            continue
        a, b = (float(x) for x in part.split("-"))
        if b <= a:
            raise ValueError(f"intervallo non valido: '{part}' (fine <= inizio)")
        out.append((a, b))
    return out


def _fmt_intervals(items):
    return "; ".join(f"{a:.1f}-{b:.1f} ({lab})" for a, b, lab in items)


def _merge(items, gap):
    items = sorted(items)
    out = []
    for a, b, lab in items:
        if out and a - out[-1][1] <= gap:
            pa, pb, plab = out[-1]
            labs = plab if lab in plab.split(", ") else f"{plab}, {lab}"
            out[-1] = (pa, max(pb, b), labs)
        else:
            out.append((a, b, lab))
    return out


def suspicious_intervals(t, fsr, gt, p):
    # t in secondi dall'inizio del file. Ritorna (intervalli [(a, b, etichetta)], inizi, fini dei contatti)
    starts, ends = contact_intervals(t, fsr, gt["abs_threshold_v"], gt["abs_peak_v"],
                                     gt["abs_min_contact_ms"], gt["abs_merge_ms"])
    items = []
    if len(starts) == 0:
        return [(t[0], t[-1], "nessun contatto")], starts, ends
    if starts[0] - t[0] > p["no_contact_s"]:
        items.append((t[0], starts[0], "senza contatti"))
    if t[-1] - ends[-1] > p["no_contact_s"]:
        items.append((ends[-1], t[-1], "senza contatti"))
    for a, b in zip(starts, ends):
        if b - a > p["standing_s"]:
            items.append((a, b, "fermo in piedi"))
    for b, a in zip(ends[:-1], starts[1:]):
        if a - b > p["no_contact_s"]:
            items.append((b, a, "senza contatti"))
    st = np.diff(starts)
    if len(st):
        med = np.median(st)
        for k in np.flatnonzero(st > p["stride_long"] * med):
            items.append((starts[k], starts[k + 1], "stride lungo"))
        for k in np.flatnonzero(st < p["stride_short"] * med):
            items.append((starts[k], starts[k + 1], "stride corto"))
    return _merge(items, p["merge_s"]), starts, ends


def _firmware(d, fs):
    # tre formati del logger: 50 Hz senza calibrazione, 50 Hz con quaternione e calibrazione,
    # 100 Hz solo grezzi (senza angoli); la frequenza scritta e' quella misurata
    if "cal_gyr" in d.columns:
        return f"nuovo 50 Hz ({d.shape[1]} colonne, con quaternione e calibrazione)"
    if "yaw" in d.columns:
        return f"vecchio 50 Hz ({d.shape[1]} colonne, senza calibrazione)"
    return f"{fs:.0f} Hz, firmware 100 Hz ({d.shape[1]} colonne, solo acc, gyr e forza)"


def analyze_file(path, cfg, params=None):
    p = {**DEFAULTS, **(params or {})}
    gt = cfg["groundtruth"]
    d = pd.read_csv(path)
    tms = d[cfg["time_col"]].to_numpy(float)
    t = (tms - tms[0]) / 1000.0
    dt = np.diff(tms)
    med_dt = float(np.median(dt))
    gaps = dt > p["gap_factor"] * med_dt
    fsr = d[cfg["fsr_col"]].to_numpy(float)

    items, starts, ends = suspicious_intervals(t, fsr, gt, p)

    acc = d[[cfg["imu_cols"][i] for i in cfg["accel_idx"]]].to_numpy(float)
    gyr_cols = [c for i, c in enumerate(cfg["imu_cols"]) if i not in cfg["accel_idx"]]
    gyr = d[gyr_cols].to_numpy(float)
    acc_sat = (np.abs(acc) >= p["sat_fraction"] * p["acc_full_scale"]).any(axis=1)
    gyr_sat = (np.abs(gyr) >= p["sat_fraction"] * p["gyr_full_scale"]).any(axis=1)
    t_sat = t[acc_sat]
    contacts_sat = int(sum(np.any(np.abs(t_sat - s) <= 0.1) for s in starts))

    new_fw = "cal_gyr" in d.columns
    notes = []
    if "stile" in d.columns:
        notes.append("stile nel CSV: " + "/".join(map(str, d["stile"].dropna().unique())))
    notes.append(f"dt mediano {med_dt:.0f} ms, dev. std. {dt.std():.2f} ms, min {dt.min():.0f}, max {dt.max():.0f}")
    if (dt <= 0).any():
        notes.append(f"{int((dt <= 0).sum())} timestamp non crescenti")
    notes.append(f"{len(starts)} contatti, stride mediano {np.median(np.diff(starts)):.2f} s" if len(starts) > 1
                 else f"{len(starts)} contatti")
    notes.append(f"acc saturo in {int(acc_sat.sum())} campioni ({contacts_sat} contatti entro ±100 ms)")
    if gyr_sat.any():
        notes.append(f"gyr saturo in {int(gyr_sat.sum())} campioni")
    notes.append(f"FSR max {fsr.max():.2f} V, {100 * np.mean(fsr >= fsr.max() - 0.05):.1f}% dei campioni a fondo scala")
    if {"yaw", "roll", "pitch"} <= set(d.columns):
        zero = (d[["yaw", "roll", "pitch"]] == 0).all(axis=1).to_numpy()
        if zero.any():
            notes.append(f"fusione BNO055 a zero per {zero.sum() * med_dt / 1000:.1f} s (non usata)")
    if new_fw:
        notes.append(f"cal_gyr = 3 per il {100 * (d['cal_gyr'] == 3).mean():.0f}%")

    row = {
        "nome": Path(path).name,
        "firmware_stimato": _firmware(d, 1000.0 * (len(tms) - 1) / (tms[-1] - tms[0])),
        "fs_media": round(1000.0 * (len(tms) - 1) / (tms[-1] - tms[0]), 3),
        "durata_s": round(t[-1], 1),
        "n_buchi": int(gaps.sum()),
        "intervalli_sospetti": _fmt_intervals(items),
        "note": "; ".join(notes),
    }
    details = {"t": t, "fsr": fsr, "starts": starts, "ends": ends, "items": items, "acc_sat_t": t_sat,
               "gap_t": t[1:][gaps]}
    return row, details


def build_inventory(raw_dir, cfg, old=None, params=None):
    # old: inventario esistente; le colonne compilate a mano vengono mantenute per nome del file
    rows, details = [], {}
    for f in sorted(Path(raw_dir).glob("*.csv")):
        if f.name == "manifest.csv":
            continue
        row, det = analyze_file(f, cfg, params)
        rows.append(row)
        details[f.name] = det
    inv = pd.DataFrame(rows, columns=AUTO_COLS)
    for c in MANUAL_COLS:
        inv[c] = ""
    if old is not None and len(old):
        old = old.set_index("nome")
        for i, r in inv.iterrows():
            if r["nome"] in old.index:
                for c in MANUAL_COLS:
                    v = old.at[r["nome"], c] if c in old.columns else ""
                    inv.at[i, c] = "" if pd.isna(v) else v
    return inv[COLUMNS], details


def read_inventory(path, raw_dir=None):
    # controlla che ogni riga abbia tante colonne quante l'intestazione: un valore scritto in coda
    # invece che nella sua colonna sposterebbe tutto senza errori
    import csv
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    header = rows[0]
    for n, r in enumerate(rows[1:], start=2):
        if r and len(r) != len(header):
            raise ValueError(f"{path}, riga {n}: {len(r)} campi invece di {len(header)}. Le colonne "
                             f"{', '.join(MANUAL_COLS)} vanno compilate al posto delle virgole vuote, non in coda")
    inv = pd.read_csv(path, dtype=str, keep_default_na=False)
    if raw_dir is not None:
        missing = [n for n in inv["nome"] if not (Path(raw_dir) / n).exists()]
        if missing:
            raise ValueError(f"{path}: file non trovati in {raw_dir}: {', '.join(missing)}")
    return inv


def keep_flag(value):
    # "" = non ancora deciso (tenuto, con avviso); sì/si/1/x/true = tenuto; no/0/false = escluso
    v = str(value).strip().lower()
    if v in ("", "sì", "si", "s", "1", "x", "true", "yes", "y"):
        return True
    if v in ("no", "n", "0", "false"):
        return False
    raise ValueError(f"valore di 'tenere' non riconosciuto: '{value}' (usare sì o no)")
