# Statistical evidence diagnostics — measured frontier (plan §7)

**Status:** published 2026-12-15; restated 2026-12-16 (2026-12-15 panel
dividend refresh). Diagnostics only; **no gate or published
number changes.** Every figure is a retrospective **development diagnostic**
on 2007-07-26..2026-11-03 (pre-T0 = development history, 4849 daily
excess-return observations, 20 registered configs). **Not confirmation
evidence.**

**Purpose.** Plan §7 ("Model selection and statistical evidence") requires, on
top of the §1 metric contract, the Deflated Sharpe Ratio (R15) with the raw
trial count, the Probability of Backtest Overfitting (R16), and block-bootstrap
Sharpe uncertainty. This record reports them for the frontier's best-in-sample
config so the negative verdict is tested against selection bias, not merely
asserted.

**Reproduce:** `.venv/bin/python research/baselines/run_stat_evidence.py`
(replays `frontier.configs()` on the frozen panel; writes `STAT_EVIDENCE.json`).

## Best-in-sample config

`A1[a-monthly]` — whole-path ann. Sharpe **0.657**, CAGR 6.17%, MaxDD 11.88%.
It is the frontier's Sharpe leader but, as FRONTIER.md records, it blows both
§1 turnover gates (annual half-turn 2.260, roll-252 4.820) and is not a
candidate.

## Deflated Sharpe Ratio (R15)

DSR = Φ[(SR − SR₀)√(T−1) / √(1 − γ₃·SR + ((γ₄−1)/4)·SR²)], per-sample SR of the
daily excess series, γ₃ = −0.270 skew, γ₄ = 7.214 kurtosis, T = 4849.

| trial count N | DSR | E[max Sharpe\|null], annualized |
|---|---|---|
| 24 (raw budget) | **0.9928** | 0.095 |
| 20 (observed configs) | 0.9931 | 0.094 |
| 10 | 0.9943 | 0.083 |
| 5 | 0.9955 | 0.071 |

Cross-trial Sharpe sd (annualized) across the 20 configs is only 0.048, so the
expected-maximum null correction is ~0.06–0.10 annualized versus the survivor's
0.657 — the DSR stays ~0.99 across the full raw-to-effective trial range.
**Reading:** the *statistical* survivorship of A1[a-monthly] is robust to the
multiple-testing haircut. This does **not** make it a candidate: DSR tests
whether the Sharpe exceeds what best-of-N noise would produce, but the config
still fails the economic §1 gates (turnover, and CAGR/Sharpe below target). A
high DSR on a config that violates the contract is a statement about
non-spuriousness, not about acceptability.

## Probability of Backtest Overfitting (R16, CSCV)

Combinatorially-symmetric cross-validation, 16 blocks, 20 configs, 12870
splits: **PBO = 0.7353** (mean OOS logit −1.091).

CSCV does **not** centre at 0.5 in finite samples: within a split each config's
OOS Sharpe is a deterministically decaying function of its IS sufficient
statistics (complement anti-correlation), so the null must be *measured* at the
exact panel shape, not assumed. Calibrated on 30 pure-noise replicates at
(T=4849, N=20, 16 blocks): **null mean 0.461 ± 0.200** [0.143, 0.868]. The real
panel's 0.7353 sits **+1.38σ** inside that band → **indistinguishable from
overfitting** on this evidence. With only 20 highly-correlated configs sharing
one forecast/universe, the cross-sectional spread is too thin for CSCV to
resolve a genuine edge; this is a power limit, reported honestly rather than
over-read.

## Block-bootstrap Sharpe CI (stationary, Politis–Romano) — sensitivity 21/63/126

Seeded, 4000 resamples, 95% intervals. A1[a-monthly] daily excess returns show
**no serial autocorrelation** (Σρ ≈ 0 over 0 lags), so the effective sample
size is the full **4849 of 4849** and the interval is stable across block
lengths:

| mean block | ann. Sharpe | 95% CI | excludes 0 |
|---|---|---|---|
| 21 | 0.657 | [0.263, 1.051] | yes |
| 63 | 0.657 | [0.289, 1.006] | yes |
| 126 | 0.657 | [0.292, 1.008] | yes |

The lower bound (~0.26–0.29) sits under the §1 Sharpe gate (1.00) even at the
point estimate: the edge is real-vs-noise but far short of target.

## Paired Sharpe-difference bootstrap vs the B4 control

Plan §7 requires paired uncertainty on the **same** portfolio and benchmark
dates, not two independent CIs. Resampling shared date blocks against B4 (the
primary control, ann. Sharpe 0.532):

**ΔSharpe = +0.124, 95% CI [−0.219, +0.458], excludes zero: no.**

The best-in-sample config's Sharpe advantage over the simple B4 control is
**not statistically distinguishable from zero**. Pairing preserves their
contemporaneous covariance, so this is the honest test of whether the extra
machinery (H1 hold threshold, monthly banding) actually beats the plain banded
control — and on development history it does not, at this power.

## Selector-rerun null (blocked placebo)

Plan §7: "Null tests must rerun the ENTIRE selector and costs; shuffling only
a winning strategy's net returns understates search bias." `selector_null.py`
does exactly that — it builds placebo panels (stationary block bootstrap,
preserving calendar, marginals, cross-correlation and rF; ex-dates stripped),
reruns **all 20 registered configs** through the full runner and cost model on
each, and records the best-in-sample Sharpe the *search* finds under the null.

Across 10 placebo panels (block mean 21), null best-in-sample Sharpe =
**0.237 ± 0.223 [−0.339, 0.397]**; the real best-in-sample (A1[a-monthly],
0.657) sits at the **100th percentile, z = +1.89**. That is **< 2σ**, so
`outside_null_band = false`: at this panel's power the real search maximum is
**not statistically distinguishable** from what pure search over this data's
statistical character produces. This reinforces, and does not overturn, the
negative result — a high percentile alone is not evidence of edge when the
search itself manufactures high maxima. Artifact: `SELECTOR_NULL.json`.

## Valuation concern — smooth / stale prices

Plan §7: "Daily NAV includes non-trade days and accrued cash, not only winning
trades ... Mark smooth or stale prices as a valuation concern." `stale_price_report`
records, per symbol, the fraction of zero-return (flat-close) days, the longest
consecutive flat run, and flags any symbol whose longest run reaches 3 sessions
(smoothed prices understate volatility and inflate Sharpe).

On the frozen panel the equity/bond ETFs are clean — SPY 0.27%, VEA 0.91%,
VWO 0.68%, IEF 0.82%, TLT 0.43%, TIP 1.55%, GLD 0.27% flat closes, longest run
≤ 2, none flagged. **BIL is the sole flagged symbol** (37.57% flat closes,
longest run 18): it is the cash proxy whose return accrues as distributions, so
a long run of flat closes is *expected*, not a stale-data defect — annotated as
such in the artifact, not silently excused. No traded ETF path carries a
smoothing valuation concern, so the frontier's Sharpe is not inflated by stale
marks. Field: `STAT_EVIDENCE.json → stale_price_report`.

## Verdict

The best-in-sample frontier config survives the multiple-testing haircut
(DSR ≈ 0.99) and has a positive block-bootstrap CI, so its edge over noise is
not an artifact of the search. But that edge is economically insufficient
(Sharpe 0.657 < 1.00 gate; turnover 4× the gate) and PBO cannot separate it
from overfitting at this panel's power. **The frontier constraint stands; these
diagnostics strengthen, and do not overturn, the negative result.**

Locked by `research/baselines/test_stat_evidence.py` (monotonicity, null
centering, determinism) — the real-panel point estimates are development
diagnostics, not gates, and are not pinned by tests.
