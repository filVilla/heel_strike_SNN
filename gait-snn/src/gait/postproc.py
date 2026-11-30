import numpy as np
from scipy.signal import find_peaks

from .metrics import event_metrics, prf


def scores_to_events(scores, fs, height, refractory_ms, shift=0):
    # shift (in campioni) viene tolto agli istanti trovati: compensa il ritardo del modello o della feature
    scores = np.asarray(scores, dtype=float)
    peaks, _ = find_peaks(scores, height=height, distance=max(1, int(round(refractory_ms * fs / 1000))))
    peaks = peaks - int(shift)
    return peaks[(peaks >= 0) & (peaks < len(scores))]


def tune_height(scores_list, events_list, fs, tol_ms, refractory_ms, grid, shift=0):
    best_h, best_f1 = None, -1.0
    for h in grid:
        tp = fp = fn = 0
        for s, ev in zip(scores_list, events_list):
            m = event_metrics(scores_to_events(s, fs, h, refractory_ms, shift), ev, fs, tol_ms)
            tp, fp, fn = tp + m["tp"], fp + m["fp"], fn + m["fn"]
        f1 = prf(tp, fp, fn)[2]
        if f1 > best_f1:
            best_h, best_f1 = float(h), f1
    return best_h, best_f1
