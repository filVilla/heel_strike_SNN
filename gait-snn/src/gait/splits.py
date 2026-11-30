import numpy as np


def _groups(trials):
    # file di origine -> (velocità, id dei tratti). I tratti di un file non vengono mai separati tra fold
    out = {}
    for t in trials:
        sp, ids = out.setdefault(t.group, (t.speed, []))
        if sp != t.speed:
            raise ValueError(f"{t.group}: tratti con velocità diverse ({sp}, {t.speed})")
        ids.append(t.id)
    return out


def kfold_by_trial(trials, k, seed=0):
    # fold stratificati per velocità; test = fold i, validation = fold i+1, train = il resto
    rng = np.random.default_rng(seed)
    groups = _groups(trials)
    folds = [[] for _ in range(k)]
    by_speed = {}
    for g, (sp, _) in groups.items():
        by_speed.setdefault(sp, []).append(g)
    for gs in by_speed.values():
        gs = list(gs)
        rng.shuffle(gs)
        for i, g in enumerate(gs):
            folds[i % k].extend(groups[g][1])
    splits = []
    for i in range(k):
        j = (i + 1) % k
        train = [tid for n, f in enumerate(folds) if n not in (i, j) for tid in f]
        s = {"name": f"fold{i}", "train": train, "val": list(folds[j]), "test": list(folds[i])}
        if not (s["train"] and s["val"] and s["test"]):
            raise ValueError(f"k={k} è troppo grande per {len(groups)} prove, c'è un fold vuoto")
        splits.append(s)
    return splits


def hold_out_speed(trials, test_speed, seed=0):
    # test = una velocità intera; la validation viene solo dalle altre, così la velocità di test non si vede mai
    rng = np.random.default_rng(seed)
    groups = _groups(trials)
    test = [tid for sp, ids in groups.values() if sp == test_speed for tid in ids]
    if not test:
        raise ValueError(f"nessuna prova con velocità '{test_speed}'")
    val = []
    for sp in sorted({sp for sp, _ in groups.values() if sp != test_speed}):
        gs = [g for g, (s, _) in groups.items() if s == sp]
        if len(gs) < 2:
            raise ValueError(f"per la velocità '{sp}' servono almeno 2 prove (una va in validation)")
        val += groups[str(rng.choice(gs))][1]
    train = [tid for sp, ids in groups.values() if sp != test_speed for tid in ids if tid not in val]
    return {"name": f"holdout_{test_speed}", "train": train, "val": val, "test": test}


def hold_out_montaggio(trials, test_ids, seed=0):
    # test = prove con il montaggio diverso; validation = una prova per velocità tra le altre, train = il resto
    rng = np.random.default_rng(seed)
    test = [t.id for t in trials if t.id in test_ids]
    if not test:
        raise ValueError("nessuna prova con il montaggio diverso")
    groups = _groups([t for t in trials if t.id not in test_ids])
    val = []
    for sp in sorted({sp for sp, _ in groups.values()}):
        gs = [g for g, (s, _) in groups.items() if s == sp]
        if len(gs) < 2:
            raise ValueError(f"per la velocità '{sp}' servono almeno 2 prove (una va in validation)")
        val += groups[str(rng.choice(gs))][1]
    train = [tid for _, ids in groups.values() for tid in ids if tid not in val]
    return {"name": "montaggio_diverso", "train": train, "val": val, "test": test}
