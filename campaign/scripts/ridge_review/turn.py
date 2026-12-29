"""Let offsetting target revisions cancel before committing to a new allocation."""

import numpy as np


def filtered(w, cov, threshold, mode):
    """Accumulate signed deviations from the last accepted target in risk units."""
    desired = w.to_numpy()
    accepted = desired.copy()
    pressure = np.zeros(w.shape[1])
    valid = np.isfinite(desired).all(axis=1) & np.isfinite(cov).all(axis=(1, 2))
    for i in range(1, len(w)):
        if not (valid[i] and valid[i - 1]):
            pressure.fill(0)
            continue
        old = accepted[i - 1]
        if mode == "split":
            # Keep both aggregate sleeves current, filter only substitution within each.
            old = old.copy()
            for group in (slice(0, 2), slice(2, 5)):
                present = old[group].sum()
                target = desired[i, group]
                if present > 0:
                    old[group] *= target.sum() / present
                else:
                    old[group] = target
        gap = desired[i] - old
        pressure = 0.75 * pressure + gap
        risk2 = pressure @ cov[i] @ pressure
        cut = mode == "exit" and gap[:2].sum() <= -0.04
        if cut or risk2 >= threshold**2 or np.abs(gap).sum() >= 0.25:
            pressure.fill(0)
        else:
            accepted[i] = old
    out = w.copy()
    out.iloc[:, :] = accepted
    return out


def family(p, w):
    """Use the last 21 daily returns to value outstanding allocation revisions."""
    if list(w) != ["SMH", "QQQ", "GLD", "TLT", "UUP"] or not p.index.equals(w.index):
        raise ValueError("Unexpected prices or targets")
    r = p[w.columns].pct_change(fill_method=None)
    cov = r.rolling(21).cov().to_numpy().reshape(len(w), 5, 5)
    for mode in ("whole", "exit", "split"):
        for bps in (7, 14):
            yield f"turn_{mode}_{bps}", filtered(w, cov, bps / 10000, mode)
