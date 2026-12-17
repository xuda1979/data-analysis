"""
FRONTIER_BOUNDS_1 / part 4b - characterise the LS oracle result.
Report-only. Loads the best v from ls_sleeve_oracle.json, rebuilds the raw
long-short combo F@v and the blend (1-w)C + w(F@v), and prints sanity stats
so we can tell a genuine high-SR direction from a clipped-tail artifact, and
see whether the optimum is an in-book OVERLAY (small w) or a REPLACEMENT (w~1).
"""
import importlib.util, json
import numpy as np, pandas as pd

BUILD = "campaign/scripts/rawew13v2_build.py"
CHAMP = "campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv"
J = "campaign/hunts/FRONTIER_BOUNDS_1/work/ls_sleeve_oracle.json"


def load_build():
    spec = importlib.util.spec_from_file_location("B", BUILD)
    B = importlib.util.module_from_spec(spec); spec.loader.exec_module(B)
    return B


def sr(r):
    s = np.std(r, ddof=1)
    return float(np.mean(r) / s * np.sqrt(252)) if s > 1e-14 else np.nan


def annvol(r):
    return float(np.std(r, ddof=1) * np.sqrt(252))


def cagr(r):
    return float(np.exp(252.0 * np.mean(np.log1p(np.clip(r, -0.999, None)))) - 1.0)


def main():
    B = load_build()
    net, relw, gross, to, df = B.build()
    champ = pd.read_csv(CHAMP, index_col=0, parse_dates=True)["ret"].astype(float)
    idmax = float(np.max(np.abs(net.values - champ.reindex(net.index).values)))
    C = net.values
    F = df.fillna(0.0).values
    names = list(df.columns)
    oos = net.index >= pd.Timestamp("2017-01-02")
    J_ = json.load(open(J))
    best = J_["best"]
    w = best["w"]
    v = np.zeros(len(names))
    for n, x in best["v"].items():
        v[names.index(n)] = x
    print("identity %.3e" % idmax)
    print("raw v l1=%.4f  nonzero=%d" % (np.abs(v).sum(), int((np.abs(v) > 1e-9).sum())))
    combo = F @ v
    blend = (1.0 - w) * C + w * combo
    for label, r in [("champ", C), ("combo F@v", combo), ("blend w=%.3f" % w, blend)]:
        print("%-14s fullSR %.4f  oosSR %.4f  cagr %.4f  annvol %.4f  min %.4f  max %.4f"
              % (label, sr(r), sr(r[oos]), cagr(r), annvol(r), r.min(), r.max()))
    # is combo return <= -1 anywhere? (tail-clip exploit check)
    print("combo_days<=-1: %d   blend_days<=-1: %d"
          % (int((combo <= -1).sum()), int((blend <= -1).sum())))
    # overlap of best-v support with champion's own IS-fitted tilt: just report w
    print("w=%.4f  -> %s" % (w, "REPLACEMENT (w~1)" if w > 0.5 else "OVERLAY"))


if __name__ == "__main__":
    main()
