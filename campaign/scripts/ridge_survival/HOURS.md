# Do synchronized intraday shocks add to the daily digital signal?

Development only, December 31, 2026, Shanghai. The preceding recovery study improved growth but failed selection. Keep all decisions. Test hourly risk transfer to the same US-listed funds, using no digital holdings. This is an adaptive follow-up on exactly the same 2,427 sessions. The two starting books are the previous loss forecast and its 0.75 point defense band control. Both require the original event indicator and neither passed the previous screen.

## Observable inputs

Use the same two [minute archives](../ridge_resources/DATA.md) with identical digests, timestamps, physical USD volume and price checks. For each UTC hour end sample only the last positive-volume minute in the preceding 15 minutes strictly before that end. Reconcile against a separate hourly grouping. No forward-filled or interpolated prices. Limit sampling to the published common dates, August 17, 2017 through June 2, 2026. The daily cutoff is 16:00 UTC, prior to that US close. Include intervening weekends in the history. A missing mark disables a return, never a license to connect across an unobserved hour.

For a one-hour return require all four series at both endpoints and a maximum price ratio of 1.005 between venues separately for BTC and ETH. Use the smallest absolute log move if all four moves have the same sign, otherwise zero. The latter is an observed disagreement. Divide the last 24 hours into two twelve-hour blocks. Require at least eight valid intervals per block. For a set of valid moves compute the square root of the sum of squared positive moves minus the square root of the sum of squared negative moves.

- **Pressure** uses the signed difference over all 24 hours, divided by 0.03. The hypothesis is that synchronized negative jumps precede tighter funding for growth assets.
- **Reversal** requires opposite signs between blocks. Use the late sign times the smaller absolute difference across blocks divided by 0.015. A recovery after broad selling may signal absorption. A late selloff after gains may signal fragility.

Clip each daily event to ±1. Incomplete days trigger no event. Average over the last three or seven calendar days including the decision date, with a fixed denominator. Set the overlay to zero outside the archive. Never trade the event on its own observation day.

## Changes and decision

Apply the following to the starting book. Positive signals move 30% times the score of unused target budget up to 95% to SMH and QQQ in existing proportions if either is held. Negative signals move 30% times the magnitude of their combined weight to cash. The defensive version alone moves 30% times the magnitude of the score from UUP to GLD for positive signals and from GLD to UUP for negative signals. The joint version does both using original balances. Preserve the other targets. This gives two parents × two event definitions × two averaging lengths × three routes, 24 proposals.

Run every case and all [preceding gates](PLAN.md). Retain the event control, require better standard growth, excess Sharpe and drawdown than the prior loss forecast even for defense-band proposals, and additionally require higher growth and excess Sharpe under all four settings and smaller standard drawdown versus the immediate parent. Rank by the lowest of the four excess Sharpes, then by name. At most one prospective nomination after verification. Include each prior candidate once in the simultaneous interval. Report all failures, diagnostics, stress tests and the share of enabled events. Repeat the leading standard rule with the new event delayed by 5, 21, 63 and 126 US decisions. These four timing controls are explanatory only.
