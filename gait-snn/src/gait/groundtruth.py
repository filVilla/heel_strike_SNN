import numpy as np
from scipy.ndimage import uniform_filter1d


def detect_heel_strikes_fsr(fsr, fs, smooth_ms=20, rel_threshold=0.3, refractory_ms=300):
    # soglia relativa tra baseline (5° percentile) e picco (99°): il 95° cadrebbe sulla baseline,
    # visto che il tallone tocca terra per poco del ciclo
    x = uniform_filter1d(np.asarray(fsr, dtype=float), size=max(1, int(round(smooth_ms * fs / 1000))), mode="nearest")
    base, peak = np.percentile(x, 5), np.percentile(x, 99)
    if peak - base <= 0:
        return np.zeros(0, dtype=int)
    thr = base + rel_threshold * (peak - base)
    above = x >= thr
    onsets = np.flatnonzero(above[1:] & ~above[:-1]) + 1
    refr = int(round(refractory_ms * fs / 1000))
    events, last = [], -10 ** 9
    for o in onsets:
        if o - last >= refr:
            events.append(int(o))
            last = o
    return np.asarray(events, dtype=int)


def detect_contacts_abs(fsr, fs, thr=0.5, peak=2.0, min_ms=40, merge_ms=200):
    # stessa logica di contatti() in comune.py: soglie in volt, pezzi vicini uniti,
    # istante interpolato sull'attraversamento della soglia e arrotondato al campione
    f = np.asarray(fsr, dtype=float)
    above = f >= thr
    rises = np.flatnonzero(~above[:-1] & above[1:]) + 1
    falls = np.flatnonzero(above[:-1] & ~above[1:]) + 1
    if len(rises):
        falls = falls[falls > rises[0]]
    n = min(len(rises), len(falls))
    merge, min_len = merge_ms * fs / 1000.0, min_ms * fs / 1000.0
    merged = []
    for a, b in zip(rises[:n], falls[:n]):
        if merged and a - merged[-1][1] < merge:
            merged[-1][1] = b
        else:
            merged.append([int(a), int(b)])
    events = []
    for a, b in merged:
        if f[a:b].max() >= peak and b - a >= min_len:
            f0, f1 = f[a - 1], f[a]
            events.append(a - 1 + (thr - f0) / (f1 - f0))
    return np.round(events).astype(int) if events else np.zeros(0, dtype=int)


def detect_events(fsr, fs, gcfg):
    if gcfg.get("method", "relative") == "absolute":
        return detect_contacts_abs(fsr, fs, gcfg["abs_threshold_v"], gcfg["abs_peak_v"],
                                   gcfg["abs_min_contact_ms"], gcfg["abs_merge_ms"])
    return detect_heel_strikes_fsr(fsr, fs, gcfg["fsr_smooth_ms"], gcfg["rel_threshold"], gcfg["refractory_ms"])


def accel_feature(imu, fs, accel_idx=(0, 1, 2), smooth_ms=10):
    # modulo dell'accelerazione senza la componente lenta (gravità), in valore assoluto
    a = np.asarray(imu, dtype=float)[:, list(accel_idx)]
    n = np.linalg.norm(a, axis=1)
    n = n - uniform_filter1d(n, size=max(1, int(fs)), mode="nearest")
    return uniform_filter1d(np.abs(n), size=max(1, int(round(smooth_ms * fs / 1000))), mode="nearest")


def estimate_latency(pairs, fs, search_ms=100):
    # pairs: lista di (feature, eventi). Ritorna (offset in campioni, MAD in ms); da stimare solo sul train
    s = int(round(search_ms * fs / 1000))
    offsets = []
    for feat, events in pairs:
        for e in np.asarray(events, dtype=int):
            lo, hi = max(0, e - s), min(len(feat), e + s + 1)
            if hi - lo >= 3:
                offsets.append(lo + int(np.argmax(feat[lo:hi])) - e)
    if not offsets:
        return 0, float("nan")
    offsets = np.asarray(offsets, dtype=float)
    med = float(np.median(offsets))
    mad = float(np.median(np.abs(offsets - med)))
    return int(round(med)), mad * 1000.0 / fs


def contact_intervals(t_s, fsr, thr=0.5, peak=2.0, min_ms=40, merge_ms=200):
    # come comune.contatti(): inizio e fine (s) di ogni contatto, sul tempo vero dei campioni
    t = np.asarray(t_s, dtype=float)
    f = np.asarray(fsr, dtype=float)
    above = f >= thr
    rises = np.flatnonzero(~above[:-1] & above[1:]) + 1
    falls = np.flatnonzero(above[:-1] & ~above[1:]) + 1
    if len(rises):
        falls = falls[falls > rises[0]]
    n = min(len(rises), len(falls))
    merged = []
    for a, b in zip(rises[:n], falls[:n]):
        if merged and t[a] - t[merged[-1][1]] < merge_ms / 1000.0:
            merged[-1][1] = b
        else:
            merged.append([int(a), int(b)])

    def cross(i):
        return t[i - 1] + (thr - f[i - 1]) / (f[i] - f[i - 1]) * (t[i] - t[i - 1])

    starts, ends = [], []
    for a, b in merged:
        if f[a:b].max() >= peak and t[b] - t[a] >= min_ms / 1000.0:
            starts.append(cross(a))
            ends.append(cross(b))
    return np.asarray(starts), np.asarray(ends)

