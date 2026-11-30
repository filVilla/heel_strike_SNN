import numpy as np

from .groundtruth import accel_feature, estimate_latency
from .metrics import event_metrics, prf
from .postproc import scores_to_events, tune_height


class ThresholdDetector:
    # soglia sul modulo dell'accelerazione; soglia e latenza si stimano solo sul train
    def __init__(self, cfg):
        self.cfg = cfg
        self.height = None
        self.offset = 0
        self.latency_mad_ms = float("nan")

    def feature(self, trial):
        return accel_feature(trial.imu, trial.fs, self.cfg["accel_idx"])

    def fit(self, trials, n_grid=60):
        ev, gt = self.cfg["eval"], self.cfg["groundtruth"]
        fs = trials[0].fs
        feats = [self.feature(t) for t in trials]
        events = [t.events for t in trials]
        self.offset, self.latency_mad_ms = estimate_latency(list(zip(feats, events)), fs, gt["latency_search_ms"])
        grid = np.quantile(np.concatenate(feats), np.linspace(0.80, 0.999, n_grid))
        self.height, self.train_f1 = tune_height(feats, events, fs, ev["tol_ms"], ev["refractory_ms"], grid, self.offset)
        return self

    def predict(self, trial):
        return scores_to_events(self.feature(trial), trial.fs, self.height, self.cfg["eval"]["refractory_ms"], self.offset)


GYRO_DEFAULTS = {
    "cutoff_hz": [2, 3, 4, 5, 6, 8, 10],      # griglia del passa-basso (Butterworth, filtfilt); una lista = tarato sul train
    "order": 2,                      # ordine del filtro (filtfilt lo raddoppia)
    "peak_distance_s": 0.6,          # distanza minima tra due picchi di metà oscillazione
    "height_quantiles": [0.5, 0.99, 25],  # griglia dell'altezza minima: quantili di omega filtrato (da, a, n)
    "search_s": 0.5,                 # finestra in cui cercare i minimi prima e dopo il picco
    "max_offset_s": 0.5,             # eventi predetti più lontani di così non contano per stimare il ritardo
    "segno": 1,                      # +1: picchi su omega; -1: picchi su -omega (asse invertito rispetto al train)
}


def sagittal_axis(gyr):
    # asse principale di rotazione: prima componente principale del giroscopio (verso arbitrario)
    g = np.asarray(gyr, dtype=float)
    _, _, vt = np.linalg.svd(g - g.mean(axis=0), full_matrices=False)
    return vt[0]


def lowpass(x, fs, cutoff_hz, order=2):
    from scipy.signal import butter, filtfilt
    b, a = butter(order, cutoff_hz / (fs / 2.0))
    return filtfilt(b, a, np.asarray(x, dtype=float))


def gyro_events(w, fs, height, distance_s, search_s):
    # picchi di metà oscillazione; heel strike = primo minimo locale dopo il picco,
    # toe-off = ultimo minimo locale prima del picco, entrambi entro search_s e senza superare i picchi vicini
    from scipy.signal import find_peaks
    peaks, _ = find_peaks(w, height=height, distance=max(1, int(round(distance_s * fs))))
    mins = np.flatnonzero((w[1:-1] < w[:-2]) & (w[1:-1] <= w[2:])) + 1
    win = int(round(search_s * fs))
    hs, to = [], []
    for k, p in enumerate(peaks):
        nxt = peaks[k + 1] if k + 1 < len(peaks) else len(w)
        prv = peaks[k - 1] if k > 0 else -1
        after = mins[(mins > p) & (mins < min(p + win, nxt))]
        before = mins[(mins < p) & (mins > max(p - win, prv))]
        if len(after):
            hs.append(after[0])
        if len(before):
            to.append(before[-1])
    return np.asarray(hs, dtype=int), np.asarray(to, dtype=int), peaks


def median_offset(preds, trues, max_samples):
    # ritardo sistematico (campioni): mediana di (predetto più vicino - vero), da stimare solo sul train
    d = []
    for p, t in zip(preds, trues):
        if len(p) == 0 or t is None:
            continue
        for e in t:
            k = np.argmin(np.abs(p - e))
            if abs(p[k] - e) <= max_samples:
                d.append(p[k] - e)
    return int(round(np.median(d))) if d else 0


class GyroDetector:
    # Baseline classica sulla velocità angolare sagittale (stessa interfaccia di ThresholdDetector).
    # omega = giroscopio proiettato sull'asse principale di rotazione della prova (come comune.omega_sagittale),
    # con il verso scelto così che l'asse sia concorde con quello medio del train. Quello del train è orientato
    # con gli eventi veri (omega > 0 nei 160 ms prima del contatto, fine del volo): le etichette servono
    # solo sul train. `segno` = -1 cerca i picchi sul segnale negato, se sul test l'asse è montato al contrario.
    # Taglio del filtro, altezza dei picchi e ritardi rispetto all'FSR si tarano solo sul train.
    def __init__(self, cfg):
        self.cfg = cfg
        self.p = {**GYRO_DEFAULTS, **cfg.get("gyro", {})}
        if self.p["segno"] not in (1, -1):
            raise ValueError("gyro.segno deve essere 1 o -1")
        acc = set(cfg["accel_idx"])
        self.gyr_idx = [i for i in range(len(cfg["imu_cols"])) if i not in acc]
        self.ref_axis = None
        self.cutoff = self.height = None
        self.offset_hs = 0

    def omega(self, trial, cutoff=None):
        gyr = np.asarray(trial.imu, dtype=float)[:, self.gyr_idx]
        axis = sagittal_axis(gyr)
        if axis @ self.ref_axis < 0:
            axis = -axis
        w = self.p["segno"] * (gyr @ axis)
        return lowpass(w, trial.fs, self.cutoff if cutoff is None else cutoff, self.p["order"])

    def _orient_on_train(self, trials):
        axes = []
        for t in trials:
            gyr = np.asarray(t.imu, dtype=float)[:, self.gyr_idx]
            a = sagittal_axis(gyr)
            w = gyr @ a
            n = int(round(0.16 * t.fs))
            pre = [w[e - n:e].mean() for e in t.events if e - n >= 0]
            axes.append(a if (np.mean(pre) if pre else w.max() + w.min()) >= 0 else -a)
        ref = np.mean(axes, axis=0)
        return ref / np.linalg.norm(ref)

    def fit(self, trials):
        ev = self.cfg["eval"]
        fs = trials[0].fs
        self.ref_axis = self._orient_on_train(trials)
        cutoffs = self.p["cutoff_hz"] if isinstance(self.p["cutoff_hz"], (list, tuple)) else [self.p["cutoff_hz"]]
        q0, q1, nq = self.p["height_quantiles"]
        max_off = int(round(self.p["max_offset_s"] * fs))
        best = (-1.0,)
        for c in cutoffs:
            ws = [self.omega(t, c) for t in trials]
            for h in np.quantile(np.concatenate(ws), np.linspace(q0, q1, int(nq))):
                raw = [gyro_events(w, fs, h, self.p["peak_distance_s"], self.p["search_s"])[0] for w in ws]
                off = median_offset(raw, [t.events for t in trials], max_off)
                tp = fp = fn = 0
                for r, t in zip(raw, trials):
                    m = event_metrics(r - off, t.events, fs, ev["tol_ms"])
                    tp, fp, fn = tp + m["tp"], fp + m["fp"], fn + m["fn"]
                f1 = prf(tp, fp, fn)[2]
                if f1 > best[0]:
                    best = (f1, c, float(h), off)
        self.train_f1, self.cutoff, self.height, self.offset_hs = best
        return self

    def _events(self, trial):
        return gyro_events(self.omega(trial), trial.fs, self.height, self.p["peak_distance_s"], self.p["search_s"])

    def predict(self, trial):
        hs = self._events(trial)[0] - self.offset_hs
        return hs[(hs >= 0) & (hs < len(trial.fsr))]
