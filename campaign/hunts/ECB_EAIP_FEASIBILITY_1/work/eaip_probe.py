"""
ECB_EAIP_FEASIBILITY_1 — REPORT_ONLY reachability probe (NOT a sealed hunt).

New keyless axis: Euro-area industrial production index (ECB Data Portal,
STS/M.I8.W.PROD.NS0010.4.000; monthly, working-day adjusted). Mechanically a
real-economy activity driver of the champion's energy/carry complex, and the
last unprobed ECB-portal candidate from DISCOVERY 9.3.

Purpose: bound whether ANY principled CAUSAL EA-IP signal, risk-scaling the
faithful book, can clear G1(OOS dSR>=+0.15)@G2(<=0.5pp full-window CAGR give)
BEFORE spending a seal. Same faithful book machinery as RTMACRO/yield_cond_probe
(pinned relw, scale actual Wg_t, full |dW| turnover @6.4bps).

Two signals: real EA IP YoY growth (12m) and 3m momentum. TWO timing modes:
  T_OPT : month-m value actionable at end of month m (optimistic)
  T_CONS: month-m value actionable 45 calendar days after month-m end (safe;
          Eurostat EA IP publishes ~ 1.5 months after the reference month)
Report-only: no candidate weights, no seal, no DEAD row.
"""
import sys, json
import numpy as np, pandas as pd

sys.path.insert(0, "/home/david/software/data-analysis/campaign/hunts/FRONTIER_BOUNDS_1/work")
from panel_book_verify import (load_B, load_pinned_relw, base_book, apply_scale,
                               sr, cagr, mdd, CHAMP, IS_END, G2_TOL, G3_SLACK, G1)

ROOT = "/home/david/software/data-analysis"
CSV = f"{ROOT}/campaign/hunts/ECB_EAIP_FEASIBILITY_1/work/ea_ip.csv"
LAG_DAYS = 45


def load_ea_ip():
    raw = pd.read_csv(CSV, low_memory=False)
    s = pd.DataFrame({"dt": pd.to_datetime(raw["TIME_PERIOD"] + "-01"),
                      "v": pd.to_numeric(raw["OBS_VALUE"], errors="coerce")})
    s = s.dropna().set_index("dt")["v"].sort_index()
    s = s[~s.index.duplicated(keep="last")]
    return s


def to_daily(series_m, book_idx, mode, lag_days=LAG_DAYS):
    """Assign each month-end value to a daily series with causal timing."""
    pts = {}
    for dt, val in series_m.items():
        if not np.isfinite(val):
            continue
        avail = (dt + pd.offsets.MonthEnd(0)) if mode == "OPT" else (dt + pd.offsets.MonthEnd(0) + pd.Timedelta(days=lag_days))
        pts[avail] = val
    ser = pd.Series(pts).sort_index()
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
    c_oos = sr(C[oos]); c_full = cagr(C); c_mdd_oos = mdd(C[oos])
    yr = np.asarray(idx.year)

    ip = load_ea_ip()
    print(f"EA IP: n={len(ip)} {ip.index.min().date()}..{ip.index.max().date()}  "
          f"IS days {int(ism.sum())} / OOS days {int(oos.sum())}")
    last = ip.index.max()
    oos_days_beyond = int((idx > last).sum())
    print(f"book days after last EA-IP print ({last.date()}): {oos_days_beyond}/{int(oos.sum())} "
          f"(ffill carry)")

    sigs = {
        "yoy":  ip / ip.shift(12) - 1.0,
        "mom3": ip / ip.shift(3) - 1.0,
    }

    thetas = np.round(np.linspace(0, 1, 21), 3)

    def evaluate(sig, sign):
        best = None
        for th in thetas:
            s = 1.0 + th * sign * sig
            net, _, _ = apply_scale(B, df, Wg, s); nv = net.reindex(idx).values
            give_is = cagr(C[ism]) - cagr(nv[ism]); m_is = mdd(nv[ism])
            ok = (give_is <= G2_TOL + 1e-15 and abs(m_is) <= abs(mdd(C[ism])) + G3_SLACK + 1e-15)
            v = (ok, sr(nv[ism]))
            if best is None or v > best[0]:
                best = (v, th)
        th = best[1]
        s = 1.0 + th * sign * sig
        net, _, _ = apply_scale(B, df, Wg, s); nv = net.reindex(idx).values
        ex20 = oos & (yr != 2020); only20 = oos & (yr == 2020)
        return dict(theta=float(th), is_sr=float(sr(nv[ism])),
                    oos_sr=float(sr(nv[oos])), oos_dsr=float(sr(nv[oos]) - c_oos),
                    give=float(c_full - cagr(nv)), oos_mdd=float(mdd(nv[oos])),
                    ex20_dsr=float(sr(nv[ex20]) - sr(C[ex20])),
                    y2020_dsr=(float(sr(nv[only20]) - sr(C[only20]))
                               if only20.sum() > 5 else float("nan")))

    print(f"\nchamp OOS SR {c_oos:.4f}  full CAGR {c_full:.4f}  OOS MDD {c_mdd_oos:.4f}  (G1 +0.150)\n")
    out = {}
    for mode in ("OPT", "CONS"):
        for fam, ser_m in sigs.items():
            daily = to_daily(ser_m.dropna(), idx, mode)
            sig = zIS(daily.values / 2.0, ism)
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
                   ea_ip_range=[str(ip.index.min().date()), str(ip.index.max().date())],
                   cells=out, robust=robust),
              open(f"{ROOT}/campaign/hunts/ECB_EAIP_FEASIBILITY_1/work/eaip_probe.json", "w"),
              indent=2)
    print("wrote eaip_probe.json")


if __name__ == "__main__":
    main()
