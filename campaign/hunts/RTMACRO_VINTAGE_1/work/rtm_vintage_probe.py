"""
RTMACRO_VINTAGE_1 — REPORT_ONLY reachability probe (NOT a sealed hunt).

Genuinely-new keyless axis: Philadelphia Fed Real-Time Data Set for
Macroeconomists (RTDSM), quarterly real-output point-in-time VINTAGE matrix
(ROUTPUTQvQd.xlsx: rows=reference quarters 1947Q1..2026Q3, cols=vintages
1965Q4..2026Q4; cell (r,v) = print for refQ r as known at vintage v; advance lag
= 1 quarter). Distinct from every DEAD_IDEAS row (levels/gates/ICP/positioning/
COT/13F/KW/TVP-VECM). Purpose: bound whether ANY principled CAUSAL RTDSM
real-time-growth signal, risk-scaling the faithful book, can clear
G1(OOS dSR>=+0.15)@G2(<=0.5pp full-window CAGR give) BEFORE spending a seal.

Same faithful book machinery as FRONTIER_BOUNDS_1 yield_cond_probe (pinned
weights, scale actual Wg_t, full |dW| turnover). Quarterly signal -> held a full
quarter on the daily book. Timing ambiguity is handled by TWO modes:
  T_OPT : vintage-v data actionable first trading day of quarter v   (optimistic)
  T_CONS: vintage-v data actionable first trading day of quarter v+1 (safe)
A seam is only "reachable" if it survives the CONSERVATIVE mode (BB3 lesson:
never bank on the optimistic timing).
Report-only: no candidate weights, no seal, no DEAD row.
"""
import csv, re, sys, json
import numpy as np, pandas as pd

sys.path.insert(0, "/home/david/software/data-analysis/campaign/hunts/FRONTIER_BOUNDS_1/work")
from panel_book_verify import (load_B, load_pinned_relw, base_book, apply_scale,
                               sr, cagr, mdd, CHAMP, IS_END, G2_TOL, G3_SLACK, G1)

ROOT = "/home/david/software/data-analysis"
# openpyxl is absent from the project venv; the workbook was dumped once to CSV
# (system python3 + openpyxl 3.1.5) so the analysis runs on pinned bytes here.
XLSX = f"{ROOT}/campaign/hunts/RTMACRO_VINTAGE_1/work/ROUTPUTQvQd.xlsx"
CSV = "/tmp/routput_csv/ROUTPUT.csv"


def qidx(y, q):  # absolute quarter index
    return y * 4 + (q - 1)


def qstart(qi):
    # first day of the quarter with absolute index qi
    return pd.Timestamp(qi // 4, qi % 4 * 3 + 1, 1)


def parse_vintage_grid():
    with open(CSV, newline="") as f:
        rows = list(csv.reader(f))
    hdr = rows[0]
    data = rows[1:]
    refs = [qidx(int(m.group(1)), int(m.group(2)))
            for m in (re.match(r"(\d{4}):Q(\d)", r[0]) for r in data)]
    vints = []
    for h in hdr[1:]:
        m = re.match(r"ROUTPUT(\d{2})Q(\d)", h)
        y = int(m.group(1)); y += 1900 if y > 40 else 2000
        vints.append(qidx(y, int(m.group(2))))

    def val(x):
        # xlsx gave floats; the CSV dump gives strings ("" for blank cells)
        if isinstance(x, (int, float)):
            return float(x)
        if isinstance(x, str):
            try:
                return float(x)
            except ValueError:
                return None
        return None

    grid = {}  # (refq, vint) -> value
    for i, q in enumerate(refs):
        for j, v in enumerate(vints):
            x = val(data[i][j + 1])
            if x is not None:
                grid[(q, v)] = x
    return grid, refs, vints


def build_vintage_signals(grid, vints):
    """Per-vintage real-time signals (all causal at that vintage)."""
    rows = {}
    for v in vints:
        known = {q: grid[(q, v)] for (q, vv) in grid if vv == v}
        if not known:
            continue
        qmax = max(known)                       # latest refQ printed at vintage v
        # real-time YoY growth: same-vintage value now vs 4 quarters earlier
        yoy = None
        if qmax - 4 in known and known[qmax - 4]:
            yoy = known[qmax] / known[qmax - 4] - 1.0
        # acceleration: change vs prior vintage's yoy
        # revision momentum: latest refQ print vs its very first (advance) print
        rev = None
        firstv = None
        for vv in vints:
            if (qmax, vv) in grid:
                firstv = vv; break
        if firstv is not None and grid[(qmax, firstv)]:
            rev = known[qmax] / grid[(qmax, firstv)] - 1.0
        rows[v] = dict(yoy=yoy, rev=rev,
                       refq=qmax, lvl=known[qmax])
    df = pd.DataFrame(rows).T.sort_index()
    # acceleration of real-time yoy (4-quarter change in the yoy series = g'' proxy)
    df["accel"] = df["yoy"].diff()
    return df


def to_daily(series_q, book_idx, mode):
    """Assign each vintage-quarter value to a daily series with causal timing."""
    s = {}
    for v, val in series_q.items():
        if not np.isfinite(val):
            continue
        t = qstart(int(v) + 1) if mode == "CONS" else qstart(int(v))
        s[t] = val
    ser = pd.Series(s).sort_index()
    ser = ser[~ser.index.duplicated(keep="last")]
    return ser.reindex(book_idx, method="ffill")


def zIS(x, ism):
    v = np.where(np.isfinite(x), x, np.nan)
    mu = float(np.nanmean(v[ism])); sd = float(np.nanstd(v[ism]))
    if sd < 1e-12:
        return np.zeros_like(v)
    z = (v - mu) / sd
    return np.where(np.isfinite(z), z, 0.0)


def main():
    B = load_B()
    champ = pd.read_csv(CHAMP, index_col=0, parse_dates=True)["ret"].astype(float)
    relw = load_pinned_relw(B)
    df, Wg = base_book(B, relw)
    idx = df.index
    C = champ.reindex(idx).values
    ism = np.asarray(idx < IS_END); oos = ~ism
    c_oos = sr(C[oos]); c_full = cagr(C); c_mdd_is = mdd(C[ism]); c_mdd_oos = mdd(C[oos])
    yr = np.asarray(idx.year)

    grid, refs, vints = parse_vintage_grid()
    vq = build_vintage_signals(grid, vints)
    print(f"vintages parsed: {len(vints)}  signal rows: {len(vq)}  "
          f"book window quarters: {int(((idx>=qstart(2008*4+1))&(idx<IS_END)).sum())} IS / "
          f"{int((idx>=IS_END).sum())} OOS days")

    thetas = np.round(np.linspace(0, 1, 21), 3)

    def evaluate(sig, sign):
        best = None
        for th in thetas:
            s = 1.0 + th * sign * sig
            net, _, _ = apply_scale(B, df, Wg, s); nv = net.reindex(idx).values
            give_is = cagr(C[ism]) - cagr(nv[ism]); m_is = mdd(nv[ism])
            ok = (give_is <= G2_TOL + 1e-15 and abs(m_is) <= abs(c_mdd_is) + G3_SLACK + 1e-15)
            v = (ok, sr(nv[ism]))
            if best is None or v > best[0]:
                best = (v, th)
        th = best[1]
        # skip theta=0 (degenerate == champion)
        s = 1.0 + th * sign * sig
        net, _, _ = apply_scale(B, df, Wg, s); nv = net.reindex(idx).values
        ex20 = oos & (yr != 2020); only20 = oos & (yr == 2020)
        return dict(theta=float(th), is_sr=float(sr(nv[ism])),
                    oos_sr=float(sr(nv[oos])), oos_dsr=float(sr(nv[oos]) - c_oos),
                    give=float(c_full - cagr(nv)), oos_mdd=float(mdd(nv[oos])),
                    ex20_dsr=float(sr(nv[ex20]) - sr(C[ex20])),
                    y2020_dsr=(float(sr(nv[only20]) - sr(C[only20]))
                               if only20.sum() > 5 else float("nan")))

    print(f"\nchamp: OOS SR {c_oos:.4f}  full CAGR {c_full:.4f}  OOS MDD {c_mdd_oos:.4f}  (G1 bar +0.150)\n")
    out = {}
    for mode in ("OPT", "CONS"):
        for fam in ("yoy", "accel", "rev"):
            daily = to_daily(vq[fam].to_dict(), idx, mode)
            sig = zIS(daily.values / 2.0, ism)  # standardise then /2
            for sign, signname in ((1.0, "on"), (-1.0, "off")):
                key = f"{mode}:{fam}:{signname}"
                r = evaluate(sig, sign)
                out[key] = r
                g123 = (r["oos_dsr"] >= G1 and r["give"] <= G2_TOL + 1e-15
                        and abs(r["oos_mdd"]) <= abs(c_mdd_oos) + G3_SLACK + 1e-15)
                print("%-16s th=%.2f OOS dSR %+.4f give %.3fpp OOS_MDD %.4f "
                      "ex2020 %+.4f 2020 %+.4f G123=%s"
                      % (key, r["theta"], r["oos_dsr"], r["give"] * 100, r["oos_mdd"],
                         r["ex20_dsr"], r["y2020_dsr"], g123))
    robust = {k: v for k, v in out.items()
              if v["oos_dsr"] >= G1 and v["give"] <= G2_TOL and v["ex20_dsr"] >= G1
              and k.startswith("CONS")}
    print("\nROBUST (CONS mode & G1 & G2 & ex-2020>=G1):", list(robust) or "NONE")
    json.dump(dict(report_only=True, champ_oos_sr=c_oos, champ_full_cagr=c_full,
                   cells=out, robust=robust),
              open(f"{ROOT}/campaign/hunts/RTMACRO_VINTAGE_1/work/rtm_vintage_probe.json", "w"),
              indent=2)
    print("wrote rtm_vintage_probe.json")


if __name__ == "__main__":
    main()
