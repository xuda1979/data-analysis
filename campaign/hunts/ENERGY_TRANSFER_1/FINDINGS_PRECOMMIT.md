# Seasonal and relative risk transfers within the existing energy book

Sealed 2026-12-23 on top of 587195e6. This is a new construction experiment.
Before the seal I read prior research (including historical evaluation results),
checked the incumbent, inspected pre-2017 sleeve activity, weekday, lag and
volatility statistics and raw commodity series. No new portfolio was scored.
All history here is reused development data.

## Hypothesis

The three oil spreads are versions of the same trade. The two gas strategies
also overlap, but one is asleep Nov–Mar. Equalising trailing risk **between**
those economic exposures can preserve the high-return block while reducing
concentration. A lagged variance ratio tests whether rapid mean reversion
makes the spread attractive even when raw volatility is high. The other
sleeves provide a minimum diversification reserve.

## Frozen design

Use the 14 input pins, fixed relative weights, vintage cutoffs, daily net
accounting, split and G−1 through G5 of REBALANCE_RULE_HUNT1 §§2–4.
Use the committed weights directly to avoid optimizer-version drift.
New data come from tools/quant/hedge_fund_strats/data_fred, SHA256 prefixes
d976280fea7b31c1 (brent), b6a2341fada3232e (wti_full), e107c359d2fde668 (natgas).
Positive common oil prices only for the log ratio. No such filter on returns
of the benchmark. All inputs to the new price signal precede the weight date
by at least seven calendar days.

* Let C be champion weights, R the fitted vector. Reserve for non-oil,
  non-gas sleeves a fraction max(their C sum, floor) of capital, preserving
  their internal C proportions. Test floors 0, .15 and .25.
* On the remaining capital keep the champion's within-oil proportions.
  In Nov–Mar put all gas weight in the year-round sleeve. Otherwise
  use the two gas sleeves in their original fitted ratio. Split oil versus
  gas by the odds below, with a gas share clipped to [.10, .55].
* For log Brent / WTI and log Henry Hub levels, compute the trailing
  42-observation RMS of daily changes. Scale by .018 and .032 respectively,
  clipping the individual scaled risks to [.4, 4]. Adjust gas risk by
  .75 outside Apr–Oct to account for less aggregate position per dollar.
  Oil reversibility = clip(1 − mean(5-step change²) /
  (5 × mean(1-step change²)), .2, 1), both means over 63 observations.
* Gas/oil odds = b × (oil risk / gas risk)^p × (.6 / reversibility)^q.
  b ∈ {.35, .5, .7}, p ∈ {.5, 1}, q ∈ {0, .5, 1}.
  Refresh at the first row of each calendar week. Mix this target with
  C at fractions .5, .75 or 1. All arms at 1.0 outer gross, CFX4 stays zero.
* Select the highest daily Sharpe on rows before 2017 only subject to
  annualised compound return ≥ max(20%, benchmark minus .25 percentage
  points), zero losing years, maximum drawdown magnitude ≤ 4%,
  incremental rebalance drag ≤ 50 bp annualised and ≤ 75 bp rolling.
  Ties go to higher return. If infeasible, report the highest training
  Sharpe as diagnostic only. Publish the training grid, advance one rule.
* Controls use the chosen parameters. V fixes the odds at b and keeps
  calendar routing. P inverts the multiplier around b. N randomly permutes
  the sequence of weekly multipliers (NumPy default_rng seed 20261223).
  The shuffle is a non-tradable diagnostic. G6 requires P and N both
  below +.15 post-2016 Sharpe relative to C. G7 requires ≥ +.05 over V.

## Decision

Require G−1 identity below 1e−12, G0 positive daily sum difference in at
least one of the three existing drawdown windows, G1 post-2016 daily
Sharpe gain ≥ .15, G2 full compound annual sacrifice ≤ .005 and return
≥ .20, G3 drawdown deterioration ≤ .01, G4/G5 incremental costs ≤ 50/75
bp and G6/G7 above. Also require gain ≥ .15 excluding 2020, zero losing
years and a positive lower 95% paired circular block-bootstrap endpoint
for post-2016 Sharpe change (21 rows, 10,000 draws, seed 20261223).
Report 5 and 63 rows, 2× outer costs, a 14-day information lag, and
year deletions as sensitivities. Never replace the champion from this run.
The applied research claim is limited to sleeve allocation on the frozen
histories. Exact spot availability, tradability and internal leverage
are outside that claim.
