# Analisi del delta encoding senza reti: stessa regola di encoding.delta_encode, in numpy.
import numpy as np


def delta_spikes(x, thr):
    # x: (T, C), thr: scalare o (C,). Ritorna (up, down) booleani (T, C): al più uno spike per canale e campione,
    # il riferimento si sposta di thr a ogni spike (come encoding.delta_encode)
    x = np.asarray(x, dtype=float)
    thr = np.broadcast_to(np.asarray(thr, dtype=float), x.shape[1:])
    ref = x[0].copy()
    up = np.zeros(x.shape, dtype=bool)
    dn = np.zeros(x.shape, dtype=bool)
    for t in range(1, len(x)):
        d = x[t] - ref
        u, n = d >= thr, d <= -thr
        ref += thr * (u.astype(float) - n.astype(float))
        up[t], dn[t] = u, n
    return up, dn


def delta_spike_counts(x, thrs):
    # numero di spike (su + giù) per campione e per soglia: (len(thrs), T, C). Più veloce di chiamare delta_spikes
    # per ogni soglia: le soglie si processano tutte insieme
    x = np.asarray(x, dtype=float)
    thrs = np.asarray(thrs, dtype=float)              # (K, C)
    ref = np.broadcast_to(x[0], thrs.shape).copy()
    out = np.zeros((len(thrs),) + x.shape, dtype=np.int8)
    for t in range(1, len(x)):
        d = x[t] - ref
        u, n = d >= thrs, d <= -thrs
        ref += thrs * (u.astype(float) - n.astype(float))
        out[:, t] = u | n
    return out


def still_noise_std(t_s, X, intervals, win_s=1.0, max_gyr_std=3.0, gyr_idx=(3, 4, 5), edge_s=0.5):
    # Deviazione standard del rumore a piede fermo, per canale: finestre di win_s dentro gli intervalli
    # (fermo in piedi), tolto l'andamento lineare; si tengono solo le finestre in cui il giroscopio è quasi fermo
    # (norma delle std degli assi < max_gyr_std °/s). Ritorna (std per finestra (W, C), maschera finestre ferme)
    t_s, X = np.asarray(t_s, dtype=float), np.asarray(X, dtype=float)
    sds = []
    for a, b in intervals:
        for w0 in np.arange(a + edge_s, b - edge_s - win_s + 1e-9, win_s):
            m = (t_s >= w0) & (t_s < w0 + win_s)
            if m.sum() < 3:
                continue
            x = X[m]
            k = np.arange(len(x))
            p = np.polyfit(k, x, 1)
            sds.append((x - (np.outer(k, p[0]) + p[1])).std(axis=0))
    sds = np.asarray(sds).reshape(-1, X.shape[1])
    still = np.linalg.norm(sds[:, list(gyr_idx)], axis=1) < max_gyr_std if len(sds) else np.zeros(0, bool)
    return sds, still
