# FRONTIER_BOUNDS_3 — report-only bound on the broad keyless ETF TREND-TILT / STATIC-ETF axis reachability

**Status: `REPORT_ONLY_NOT_A_HUNT`.** No seal, no `FINDINGS_PRECOMMIT.md`, no candidate
weight vector entered into the book, no gate statistic on any tradeable rule. This exists
solely to test a feasibility question that the DEAD_IDEAS frontier left open:

> Every rule-change family on existing on-disk data is measured-closed (static-add,
> static reallocation, meta-label both activations, rebalance-tilt). The only surviving
> seam is a *genuinely new data axis*. FRONTIER_BOUNDS_1/2 bounded the in-book
> reweight/add seams. **Before spending a sealed cycle on a broad long-only ETF
> overlay (trend-tilt / static ETF blend) — a new data axis (the 12 non-champion ETFs)
> never tested in-book — is any CAUSAL rule on that axis able to clear G1 (+0.15 OOS
> dSR) while paying ≤0.5pp full-window CAGR (G2)?**

The answer computed here is: a 20-ETF static **hindsight oracle clears G1** (+0.180274 at
exactly the 0.5pp G2 give-up), but **every causal rule collapses** — an IS-only-fitted
static blend pays +0.063; a strict-T+1 MA-trend tilt pays ≤+0.037 and costs 1.85–2.1pp
CAGR; the other causal classes (constant-EW / cross-sectional momentum / inverse-vol) only
reach useful dSR by violating G2. The seam is **causally closed**. The prior session's
apparent "+0.728" trend-tilt was a **1-day-lookahead artifact** (MA at t vs return at t),
disproved under strict T+1.

Date: 2026-11-30. Goal `acf655b0-c0fe-4f4c-926b-d16302e4ee8c`.

---

## 1. Why this probe was needed

Prior cycles closed every *rule-change-on-existing-data* family from the hunt side
(DEAD_IDEAS): WEIGHTRULE_HUNT1, CARRYBLOCK_ALLOC_HUNT1, META_LABEL_HUNT1/HUNT2,
REBALANCE_RULE_HUNT1, FRONTIER_BOUNDS_1 (static-add ≤+0.103), FRONTIER_BOUNDS_2 (static
reallocation reachability-closed), BOOK_REWEIGHT_ORACLE_1 (+wf_refit). The projected
FRONTIER_BOUNDS_2 finding was explicit: *"new data axis is the only surviving move."*

`research/data/panel/` holds 20 ETFs (the 8 already in-book: SPY VEA VWO IEF TLT TIP GLD
BIL; plus 12 **new**: QQQ IWM DBC HYG LQD SLV IYR SHY UUP GDX EEM EWJ), all with
inception ≤2007-07-26 (VEA latest), zero null adjclose, full coverage to the champion
window end (2026-08-28). The 12 new ETFs are a genuinely new long-only keyless data axis.
This probe asks whether the axis is *causally capturable*, i.e. whether it is a lawful hunt
or only a hindsight artifact.

---

## 2. Method

Book return series `MV` is `(N,21)`: column 0 = champion daily return (the pinned
`GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv`, 4806 rows), columns 1..20 = the 20 ETFs'
daily returns, all aligned on the champion's calendar. Every reported statistic uses the
champion conventions: SR = mean/std(ddof=1)·√252; CAGR = exp(252·mean(ln(1+r)))−1;
OOS = 2017-01-02..2026-08-28; IS < 2017-01-01; cost 6.4e-4 one-side on |ΔW|; gear 1.0.

**Construction identity (G-1 style).** With ETF mass `s_mass=0` every tilt reduces to the
champion exactly: `max|net − champ| = 0.00e+00` (exact). Confirms no off-by-one in the
blend/cost path.

**Arm ladder (all measured in one frozen script run):**

1. **Static 20-ETF SLSQP oracle (`static_oracle_20`)** — maximise OOS SR over
   `w ∈ [0,1]^20, Σ=1`, constraint `CAGR(champ·w0 + ETFs·w) ≥ base_cagr − 0.5pp`. Pure
   hindsight feasibility bound (not a tradeable rule).
2. **IS-only-fit static SLSQP (`static_isfit`)** — same objective but fitted on IS
   (SR/CAGR), then scored honestly OOS. This is the lawful static blend.
3. **Strict-T+1 MA-trend tilt grid** — for each ETF, `above = level > level.rolling(lb).mean()`;
   the signal is **lagged one day** (`v = [0, v[:-1]]`) so a day-t position uses data only
   through t−1. Tilt `s_mass` of the book into the currently-"above" ETFs (equal-weight
   within the gate, champion keeps `1−s_mass` when no gate is up), turnover charged on
   |ΔW|. Grid `lag∈{0,1} × lb∈{100,150,200,250} × mass∈{0.05..0.40}`. **lag=0 is the
   lookahead version** included only to expose the artifact.
4. **Other causal classes (`causal_rules`, 70 rule cells, all strict T+1):**
   `const_ew` (no-fit equal-weight blend at mass), `xmom` (top-k trailing H-day return,
   causal via `mom[t−1]`, blend at mass), `invvol` (60d realised-vol weights, lagged).
   Selection rule throughout = max IS SR s.t. IS CAGR ≥ IS-base − 0.5pp.

Negative control: per-ETF time-scramble permutation of the gate vector (destroys trend
information, preserves marginal). Champion sha256 re-checked unchanged after the run.

---

## 3. Feasibility oracle — the ladder collapses causally

| Rung | Rule | OOS dSR | full CAGR cost (pp) | G1 (+0.15)? | G2 (≤0.5pp)? |
|---|---|---|---|---|---|
| 8-ETF static oracle (etf_oracle.py, prior) | hindsight SLSQP, 8 ETFs | **+0.118434** | 0.500 | ✗ | ✓ |
| **20-ETF static oracle** | hindsight SLSQP, 20 ETFs | **+0.180274** | 0.500 | ✓ | ✓ |
| 20-ETF static **IS-fit** | lawful static blend | **+0.062597** | 0.687 | ✗ | ✗ |
| MA-trend, lag=1 (causal) | best cell lb250 m0.10 | **+0.0372** net | +1.850 | ✗ | ✗ |
| const-EW best G2-ok | m0.02 | **+0.0307** | +0.349 | ✗ | ✓ |
| cross-sec momentum best G2-ok | H252 k8 m0.10 | ~+0.083 | +1.43 | ✗ | ✗ |
| inverse-vol (best ANY) | m0.30 | **+0.1892** | +6.780 | ✓ | ✗ |

Static 20-ETF oracle weights: `CHAMP 0.9184 + QQQ 0.0654 + GLD 0.0107 + GDX 0.0054`
(all others ~0). It clears G1 at exactly the 0.5pp G2 budget. But this is pure hindsight:
the **IS-only-fitted** version selects `CHAMP 0.9474 + QQQ 0.0266 + TLT 0.0231 + LQD 0.0029`
and delivers only **+0.0626** OOS at a 0.687pp cost. The oracle's edge does not survive
causal selection — consistent with the FRONTIER_BOUNDS_2 pattern (oracle reachable,
causal rules collapse).

**The lookahead artifact.** With `lag=0` the MA-trend grid shows OOS dSR from +0.130 to
**+1.052** — the prior session's "+0.728" lives here. Under **strict T+1 (`lag=1`)** the
entire 32-cell MA-trend grid collapses: the best net OOS dSR is **+0.0372** (lb250 m0.10),
which *still* costs +1.85pp full CAGR (G2 fail); every mass ≥ 0.15 is OOS-NEGATIVE
(mass 0.20 mean −0.035, 0.25 −0.114, 0.40 −0.561). The small-mass cells that stay positive
(+0.017..+0.037) all pay +0.9..+2.1pp of CAGR. So the unlagged signal is entirely a
one-day-lookahead; the causal signal is *risk* not *return*.

**Other causal classes.** `invvol_m0.30` does reach +0.1892 net OOS dSR — but pays
**+6.78pp** full CAGR (vol-targeting lifts SR purely by shrinking a high-CAGR book), a
categorical G2 violation. `const_ew` only reaches +0.152 at mass 0.15 and fails G2
(passive diversification lifts SR through CAGR give-up, not skill). The only G2-ok causal
rule on the whole axis pays **+0.031**, ~5x short of the +0.15 bar.

---

## 4. Reachability verdict

- The 12-new-ETF axis is **genuinely new** (not in any of the 12 champion sleeves) and
  its **hindsight** static oracle clears G1+G2 (+0.180 at 0.500pp).
- But **no causal rule** on this axis clears G1 while paying G2: the lawful static blend
  is +0.063 (G1+G2 fail); the strict-T+1 trend tilt is ≤+0.037 and pays CAGR; the
  high-dSR causal rules (invvol, const-EW high-mass) clear G1 only by violating G2.
- The prior "+0.728" trend tilt was a **1-day-lookahead artifact** — disproved.
- Therefore the broad long-only keyless ETF axis is **causally closed at this config**,
  analogous to FRONTIER_BOUNDS_1 (static-add ≤+0.103) and FRONTIER_BOUNDS_2 (reallocation
  reachability-closed). Oracle reachability is pure hindsight; no lawful capturable edge.

**Conclusion: not a lawful hunt — no `FINDINGS_PRECOMMIT.md`, no sealed cycle, no DEAD
row (report-only, per the BB1/BB2 precedent). The ETF data axis is closed.**

---

## 5. Artifact inventory (sha256)

| Artifact | sha256 |
|---|---|
| `work/trend_tilt_probe.py` | `dedf841d300b98087afbf982cf24a15c` |
| `work/trend_tilt_probe.json` | `fbab2a0c937bbc16ef968458a8a953d8` |
| `work/etf_oracle.py` (8-ETF, prior) | `e38bc8e9c553ad9e0f7569d5e0992796` |
| `work/etf_oracle.json` (8-ETF, prior) | `ef9e6b57cf7c61c9f6416bce78710400` |
| `research/data/panel/DGS10.csv` | `4adadec572a6ff0f…` |
| `research/data/panel/DGS3MO.csv` | `5292013305645867…` |
| `research/data/panel/coverage_report.json` | `19d5dbfde6a54851…` |

Champion baseline artifact `campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv`
sha256 `a8ed233bd0f6fd5dad4056fda8fbd4cd` — re-verified unchanged after the run.

Reproduce: `.venv/bin/python campaign/hunts/FRONTIER_BOUNDS_3/work/trend_tilt_probe.py`
(≈90 s). Identity control `max|net−champ|` must print `0.00e+00`.
