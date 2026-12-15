# Statistical evidence diagnostics — measured frontier (plan §7)

**Status:** published 2026-12-15. Diagnostics only; **no gate or published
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

`A1[a-monthly]` — whole-path ann. Sharpe **0.655**, CAGR 6.16%, MaxDD 11.88%.
It is the frontier's Sharpe leader but, as FRONTIER.md records, it blows both
§1 turnover gates (annual half-turn 2.260, roll-252 4.820) and is not a
candidate.

## Deflated Sharpe Ratio (R15)

DSR = Φ[(SR − SR₀)√(T−1) / √(1 − γ₃·SR + ((γ₄−1)/4)·SR²)], per-sample SR of the
daily excess series, γ₃ = −0.270 skew, γ₄ = 7.213 kurtosis, T = 4849.

| trial count N | DSR | E[max Sharpe\|null], annualized |
|---|---|---|
| 24 (raw budget) | **0.9927** | 0.095 |
| 20 (observed configs) | 0.9930 | 0.094 |
| 10 | 0.9942 | 0.083 |
| 5 | 0.9954 | 0.071 |

Cross-trial Sharpe sd (annualized) across the 20 configs is only 0.048, so the
expected-maximum null correction is ~0.06–0.10 annualized versus the survivor's
0.655 — the DSR stays ~0.99 across the full raw-to-effective trial range.
**Reading:** the *statistical* survivorship of A1[a-monthly] is robust to the
multiple-testing haircut. This does **not** make it a candidate: DSR tests
whether the Sharpe exceeds what best-of-N noise would produce, but the config
still fails the economic §1 gates (turnover, and CAGR/Sharpe below target). A
high DSR on a config that violates the contract is a statement about
non-spuriousness, not about acceptability.

## Probability of Backtest Overfitting (R16, CSCV)

Combinatorially-symmetric cross-validation, 16 blocks, 20 configs, 12870
splits: **PBO = 0.7353** (mean OOS logit −1.093).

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

## Block-bootstrap Sharpe CI (stationary, Politis–Romano)

Mean block 21 sessions, 4000 seeded resamples, 95% interval:
**ann. Sharpe 0.655 [0.260, 1.050]**, excludes zero. The lower bound (0.26)
is well under the §1 Sharpe gate (1.00) even at the point estimate, echoing the
frontier verdict: the edge is real-vs-noise but far short of target.

## Verdict

The best-in-sample frontier config survives the multiple-testing haircut
(DSR ≈ 0.99) and has a positive block-bootstrap CI, so its edge over noise is
not an artifact of the search. But that edge is economically insufficient
(Sharpe 0.655 < 1.00 gate; turnover 4× the gate) and PBO cannot separate it
from overfitting at this panel's power. **The frontier constraint stands; these
diagnostics strengthen, and do not overturn, the negative result.**

Locked by `research/baselines/test_stat_evidence.py` (monotonicity, null
centering, determinism) — the real-panel point estimates are development
diagnostics, not gates, and are not pinned by tests.
