import numpy as np


def match_events(pred, true, tol_samples):
    # abbinamento uno a uno, dalle coppie più vicine
    pred = np.asarray(pred, dtype=float)
    true = np.asarray(true, dtype=float)
    if len(pred) == 0 or len(true) == 0:
        return []
    d = np.abs(pred[:, None] - true[None, :])
    pi, ti = np.nonzero(d <= tol_samples)
    order = np.argsort(d[pi, ti], kind="stable")
    used_p, used_t, pairs = set(), set(), []
    for k in order:
        p, t = int(pi[k]), int(ti[k])
        if p in used_p or t in used_t:
            continue
        used_p.add(p)
        used_t.add(t)
        pairs.append((p, t))
    return pairs


def event_metrics(pred, true, fs, tol_ms):
    # errore di timing positivo = evento predetto in ritardo
    pred = np.asarray(pred, dtype=float)
    true = np.asarray(true, dtype=float)
    pairs = match_events(pred, true, tol_ms * fs / 1000.0)
    tp = len(pairs)
    return {
        "tp": tp,
        "fp": len(pred) - tp,
        "fn": len(true) - tp,
        "timing_errors_ms": [(pred[p] - true[t]) * 1000.0 / fs for p, t in pairs],
    }


def prf(tp, fp, fn):
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0.0
    return precision, recall, f1


def aggregate(metric_list):
    tp = sum(m["tp"] for m in metric_list)
    fp = sum(m["fp"] for m in metric_list)
    fn = sum(m["fn"] for m in metric_list)
    errs = np.concatenate([np.asarray(m["timing_errors_ms"], dtype=float) for m in metric_list]) if metric_list else np.zeros(0)
    precision, recall, f1 = prf(tp, fp, fn)
    return {
        "tp": tp, "fp": fp, "fn": fn,
        "precision": precision, "recall": recall, "f1": f1,
        "timing_mean_ms": float(errs.mean()) if len(errs) else float("nan"),
        "timing_std_ms": float(errs.std()) if len(errs) else float("nan"),
    }

