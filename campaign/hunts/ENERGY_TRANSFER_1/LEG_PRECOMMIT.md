# Gross leg shocks as a constraint on relative-value allocations

Third exploration, 2026-12-23. The separate-reserve run passed the return
test and missed the Sharpe improvement threshold. Inspection of the largest
moves (including March 2020) motivated this extension. This is development
on an exposed sample. No claim of a fresh test.

## Motivation and specification before running this rule

Spread volatility can be low when both commodity legs are moving rapidly
in the same direction. A small relative move need not mean that either
leg is safe. A rolling maximum also avoids recrossing a volatility limit
repeatedly. Keep some exposure after a shock because rapid reversals are
the opportunity the oil strategy trades.

* Start with the fixed seasonal targets in RESERVE_PRECOMMIT. Keep
  the exact reserve routing and the seven-day delay.
* For each raw asset measure the maximum absolute log price change over
  ten observations. Oil stress is the larger individual peak divided
  by .075, gas stress is the single peak divided by .12. Include the
  existing RMS risk ratios from the reserve run. At each date a sector's
  stress is the maximum of its individual and RMS ratios.
* Multiply each sector allocation by 1 / max(1, stress), floored at
  one third of normal size. Use the same V (calendar only), P (half-year
  shift), N (same budget shuffle), 14-day lag, costs and year deletion
  tests. Also report the two new shock thresholds moved together by
  ±25% and the plain reserve rule. Use the original study's complete
  gates, including the ex-2020 and interval requirements.
* Report the 21-row 95% paired intervals and wider intervals with tail
  area .025/6 per tail to account for three primary runs and two metrics.
  These intervals still condition on the rule, excluding prior searches
  and the effect of reviewing the evaluation period. Secondary settings
  are diagnostics only. No champion artifact changes.
