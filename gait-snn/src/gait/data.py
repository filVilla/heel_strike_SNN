from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd


@dataclass
class Trial:
    id: str
    speed: str
    t_ms: np.ndarray
    imu: np.ndarray             # (T, C)
    fsr: np.ndarray             # (T,)
    fs: float
    events: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=int))
    source: str = ""            # file di origine: i tratti dello stesso file restano nello stesso fold
    t0_s: float = 0.0           # inizio del tratto, in secondi dall'inizio del file

    @property
    def group(self):
        return self.source or self.id

    @property
    def duration_s(self):
        return len(self.fsr) / self.fs


def resample_uniform(t_ms, values, fs):
    # i timestamp del firmware non sono mai perfettamente regolari
    t = np.asarray(t_ms, dtype=float)
    values = np.asarray(values, dtype=float)
    order = np.argsort(t, kind="stable")
    t, values = t[order], values[order]
    keep = np.concatenate([[True], np.diff(t) > 0])
    t, values = t[keep], values[keep]
    grid = np.arange(t[0], t[-1], 1000.0 / fs)
    out = np.stack([np.interp(grid, t, values[:, i]) for i in range(values.shape[1])], axis=1)
    return grid - grid[0], out


def _runs(mask):
    # (inizio, fine) dei tratti consecutivi a True
    edges = np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)))


def load_trial_segments(path, speed, cfg, exclude=()):
    # Toglie i primi trim_start_s secondi e gli intervalli `exclude` [(a, b) in s dall'inizio del file].
    # Ogni tratto continuo che resta (almeno min_segment_s) diventa un Trial: niente interpolazione sui tagli.
    df = pd.read_csv(path)
    tcol = cfg.get("time_col", "t_ms")
    cols = list(cfg["imu_cols"]) + [cfg["fsr_col"]]
    missing = [c for c in [tcol] + cols if c not in df.columns]
    if missing:
        raise ValueError(f"{path}: mancano le colonne {missing} (vedi time_col, imu_cols, fsr_col nella config)")
    t = df[tcol].to_numpy(float)
    rel = (t - t[0]) / 1000.0
    keep = rel >= cfg.get("trim_start_s", 0)
    for a, b in exclude:
        keep &= ~((rel >= a) & (rel < b))
    runs = [(i, j) for i, j in _runs(keep) if rel[j - 1] - rel[i] >= cfg.get("min_segment_s", 0) and j - i >= 2]
    stem = Path(path).stem
    values = df[cols].to_numpy(float)
    trials = []
    for k, (i, j) in enumerate(runs):
        grid, arr = resample_uniform(t[i:j], values[i:j], cfg["fs_hz"])
        trials.append(Trial(
            id=stem if len(runs) == 1 else f"{stem}_seg{k}",
            speed=str(speed),
            t_ms=grid,
            imu=arr[:, :-1].astype(np.float32),
            fsr=arr[:, -1].astype(np.float32),
            fs=float(cfg["fs_hz"]),
            source=stem,
            t0_s=float(rel[i]),
        ))
    return trials


def load_trial(path, speed, cfg):
    segs = load_trial_segments(path, speed, cfg)
    if len(segs) != 1:
        raise ValueError(f"{path}: attesi un solo tratto, trovati {len(segs)}")
    return segs[0]


def load_dataset(raw_dir, cfg):
    # Con cfg["inventory"] (se il file esiste) legge tenere, velocita ed escludi_intervalli dall'inventario;
    # altrimenti manifest.csv: file, speed e, se serve, use (0 = prova esclusa)
    from .inventory import keep_flag, parse_intervals, read_inventory

    raw_dir = Path(raw_dir)
    inv_path = cfg.get("inventory")
    if inv_path and Path(inv_path).exists():
        inv = read_inventory(inv_path, raw_dir)
        trials, undecided = [], []
        for r in inv.itertuples():
            if not keep_flag(r.tenere):
                continue
            if not str(r.tenere).strip():
                undecided.append(r.nome)
            speed = str(r.velocita).strip()
            if not speed:
                d = pd.read_csv(raw_dir / r.nome, usecols=lambda c: c == "stile")
                styles = d["stile"].dropna().unique() if "stile" in d else []
                if len(styles) != 1:
                    raise ValueError(f"{r.nome}: velocita vuota nell'inventario e stile non univoco nel CSV")
                speed = str(styles[0])
            trials += load_trial_segments(raw_dir / r.nome, speed, cfg, parse_intervals(r.escludi_intervalli))
        if undecided:
            print(f"attenzione: 'tenere' non compilato per {', '.join(undecided)} (prove tenute)")
        return trials
    manifest = pd.read_csv(raw_dir / "manifest.csv")
    if "use" in manifest.columns:
        manifest = manifest[manifest["use"].fillna(1).astype(int) != 0]
    return [load_trial(raw_dir / r.file, r.speed, cfg) for r in manifest.itertuples()]


def build_manifest(raw_dir, style_col="stile"):
    rows = []
    for f in sorted(Path(raw_dir).glob("*.csv")):
        if f.name == "manifest.csv":
            continue
        d = pd.read_csv(f)
        styles = d[style_col].dropna().unique() if style_col in d.columns else []
        rows.append({
            "file": f.name,
            "speed": styles[0] if len(styles) == 1 else "",
            "use": 1,
            "n_styles": len(styles),
            "calibration_cols": int("cal_gyr" in d.columns),
            "duration_min": round((d.iloc[-1, 0] - d.iloc[0, 0]) / 60000.0, 2),
            "median_dt_ms": float(d.iloc[:, 0].diff().median()),
        })
    return pd.DataFrame(rows)


def gaussian_target(events, length, sigma_samples):
    y = np.zeros(length, dtype=np.float32)
    idx = np.arange(length)
    for e in np.asarray(events, dtype=int):
        lo = max(0, int(e - 4 * sigma_samples))
        hi = min(length, int(e + 4 * sigma_samples) + 1)
        if hi > lo:
            y[lo:hi] = np.maximum(y[lo:hi], np.exp(-0.5 * ((idx[lo:hi] - e) / sigma_samples) ** 2))
    return y


def fit_normalizer(trials):
    X = np.concatenate([t.imu for t in trials], axis=0)
    return X.mean(axis=0).astype(np.float32), (X.std(axis=0) + 1e-8).astype(np.float32)


def random_crops(xs, ys, crop_len, batch, rng):
    X = np.empty((batch, crop_len, xs[0].shape[1]), dtype=np.float32)
    Y = np.empty((batch, crop_len), dtype=np.float32)
    for b in range(batch):
        i = int(rng.integers(len(xs)))
        if len(xs[i]) < crop_len:
            raise ValueError(f"prova troppo corta ({len(xs[i])} campioni) per crop_len={crop_len}")
        s = int(rng.integers(0, len(xs[i]) - crop_len + 1))
        X[b], Y[b] = xs[i][s:s + crop_len], ys[i][s:s + crop_len]
    return X, Y
