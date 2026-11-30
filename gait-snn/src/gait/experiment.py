from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from .baselines import GyroDetector, ThresholdDetector
from .data import fit_normalizer, load_dataset
from .groundtruth import detect_events
from .metrics import aggregate, event_metrics
from .postproc import scores_to_events, tune_height
from .splits import hold_out_montaggio, hold_out_speed, kfold_by_trial


def load_config(path):
    with open(path) as f:
        return yaml.safe_load(f)


def cfg_path(cfg, key, given=None):
    # percorso passato da riga di comando, altrimenti quello in paths della config (raw, processed, results)
    return given if given is not None else cfg["paths"][key]


def load_trials(raw_dir, processed_dir, cfg):
    return _add_events(load_dataset(raw_dir, cfg), processed_dir, cfg)


def load_montaggio_trials(raw_dir, processed_dir, cfg):
    # prove con la cavigliera montata in modo diverso (splits.montaggio): escluse dal training, usate solo come test.
    # Velocità e intervalli esclusi vengono dall'inventario, come per le altre prove.
    from .data import load_trial_segments
    from .inventory import parse_intervals, read_inventory
    names = cfg["splits"].get("montaggio") or []
    if not names:
        raise ValueError("nessuna prova in splits.montaggio della config")
    inv = read_inventory(cfg["inventory"], raw_dir).set_index("nome")
    trials = []
    for n in names:
        r = inv.loc[n]
        trials += load_trial_segments(Path(raw_dir) / n, r.velocita, cfg, parse_intervals(r.escludi_intervalli))
    return _add_events(trials, processed_dir, cfg)


def _add_events(trials, processed_dir, cfg):
    # gli eventi in events_manual/ hanno la precedenza su quelli calcolati dall'FSR
    for t in trials:
        f = Path(processed_dir) / "events_manual" / f"{t.id}.npy"
        t.events = np.load(f).astype(int) if f.exists() else detect_events(t.fsr, t.fs, cfg["groundtruth"])
    return trials


def _stems(names):
    return {Path(n).stem for n in names}


def make_splits(trials, protocol, cfg):
    if protocol == "kfold":
        return kfold_by_trial(trials, cfg["splits"]["kfold"])
    if protocol == "speed":
        return [hold_out_speed(trials, sp) for sp in cfg["splits"]["speeds"]]
    if protocol == "montaggio":
        return [hold_out_montaggio(trials, {t.id for t in trials if t.source in _stems(cfg["splits"]["montaggio"])})]
    raise ValueError(f"protocollo sconosciuto: {protocol}")


def run_split(trials, split, method, cfg, seed=0, preds_dir=None):
    # preds_dir: se dato, salva gli heel strike predetti di ogni prova di test (<metodo>_<split>_seed<seed>_<prova>.npy)
    by_id = {t.id: t for t in trials}
    tr, va, te = ([by_id[i] for i in split[k]] for k in ("train", "val", "test"))
    ev = cfg["eval"]
    extra, preds, infos = {}, {}, {}

    if method == "threshold":
        det = ThresholdDetector(cfg).fit(tr)
        preds = {t.id: det.predict(t) for t in te}
        extra = {"height": det.height, "latency_ms": det.offset * 1000.0 / tr[0].fs}
    elif method == "gyro":
        det = GyroDetector(cfg).fit(tr)
        preds = {t.id: det.predict(t) for t in te}
        extra = {"height": det.height, "cutoff_hz": det.cutoff, "latency_ms": det.offset_hs * 1000.0 / tr[0].fs,
                 "train_f1": det.train_f1}
    else:
        from .train import delay_samples, predict_trial, train_model   # torch serve solo qui

        norm = fit_normalizer(tr)
        model = train_model(method, tr, va, norm, cfg, seed)
        va_out = [predict_trial(model, method, t, norm, cfg, seed) for t in va]
        va_scores = [s for s, _ in va_out]
        delay = delay_samples(cfg, tr[0].fs)
        # F1 sul validation (con l'altezza tarata lì): serve a scegliere gli iperparametri senza guardare il test
        height, val_f1 = tune_height(va_scores, [t.events for t in va], tr[0].fs, ev["tol_ms"], ev["refractory_ms"], np.linspace(0.05, 0.95, 19), shift=delay)
        for t in te:
            scores, info = predict_trial(model, method, t, norm, cfg, seed)
            preds[t.id], infos[t.id] = scores_to_events(scores, t.fs, height, ev["refractory_ms"], shift=delay), info
        extra = {"height": height, "val_f1": val_f1}
        for key in ("hidden_spikes_per_s", "input_spikes_per_s"):
            vals = [i[key] for _, i in va_out if key in i]
            if vals:
                extra[f"val_{key}"] = float(np.mean(vals))

    if preds_dir is not None:
        Path(preds_dir).mkdir(parents=True, exist_ok=True)
        for t in te:
            np.save(Path(preds_dir) / f"{method}_{split['name']}_seed{seed}_{t.id}.npy", np.asarray(preds[t.id], dtype=int))
    per_trial = {t.id: event_metrics(preds[t.id], t.events, t.fs, ev["tol_ms"]) for t in te}
    rows = []
    for sp in sorted({t.speed for t in te}) + ["all"]:
        sel = [t for t in te if sp == "all" or t.speed == sp]
        row = {"split": split["name"], "method": method, "seed": seed, "speed": sp, **aggregate([per_trial[t.id] for t in sel]), **extra}
        for key in ("hidden_spikes_per_s", "input_spikes_per_s"):
            vals = [infos[t.id][key] for t in sel if t.id in infos and key in infos[t.id]]
            row[key] = float(np.mean(vals)) if vals else float("nan")
        rows.append(row)
    return rows


def run_experiment(methods, protocol, cfg, raw_dir, processed_dir, out_csv, seeds=None, only_split=None):
    # only_split: nome di un solo split (es. fold0) per le prove rapide
    trials = load_trials(raw_dir, processed_dir, cfg)
    if protocol == "montaggio":
        trials += load_montaggio_trials(raw_dir, processed_dir, cfg)
    splits = make_splits(trials, protocol, cfg)
    if only_split:
        splits = [s for s in splits if s["name"] == only_split]
        if not splits:
            raise ValueError(f"split {only_split} inesistente")
    seeds = cfg["training"]["seeds"] if seeds is None else seeds
    preds_dir = Path(out_csv).parent / "predizioni" / Path(out_csv).stem   # per i grafici degli errori (07_errori.py)
    rows = []
    for method in methods:
        for split in splits:
            for seed in ([0] if method in ("threshold", "gyro") else seeds):
                print(f"[{protocol}] {method} {split['name']} seed={seed}", flush=True)
                rows += [{"protocol": protocol, **r} for r in run_split(trials, split, method, cfg, seed, preds_dir)]
    df = pd.DataFrame(rows)
    Path(out_csv).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False)
    return df
