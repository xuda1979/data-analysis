# Can the cost of a temporary loss improve the incremental forecast?

Adaptive follow-up after all 34 stress and cost variants failed. The drift filter reduced churn but the SMH timing changes were expensive. Leave the growth targets responsive in the cost arm below. Do not use any prospective data. Apply every window, screening, reporting, ledger and ranking rule from [the first study](PLAN.md), including the parent comparisons. Adjust the simultaneous interval over both funding families together. No previous choice is reopened.

The existing incremental forecast predicts an endpoint. A profitable exit can hide a prolonged or deep interim loss. Learn whether the incremental information in Retest's positioning predicts the *shape* of future price paths in the five core funds. The endpoints below are training labels only, never marks or fills.

## Forecast

Use Transfer's exact price and state inputs, 42-session horizon, 14 bp round-trip legs, 63-day volatility floor of 25 bp per day, 504-day initial history, 21-session refits and rolling training cap of 1,008. At origin t form one path for each entry at t+1 and t+2. On holding days one through 42 compute return at the observed close after round-trip costs, including dated income after entry through the marked day. Subtract the following nonnegative path penalties, i.e. use their negatives as the three labels. Use the entry wealth as an extra initial mark for the first and second penalties.

- Depth is the worst shortfall below entry wealth.
- Surrender is the largest decline from any prior peak in units of entry wealth.
- Delay is the average of the 42 shortfalls below entry wealth, counting profitable days as zero.

Average the two negative penalties, divide by the volatility at origin times the square root of 42 and clip to the interval [−3, 0]. Fit only through the last label that ended strictly before each refit. Use the state score minus the price score as in the original incremental forecast. Retain the five-day score average. No path overlay for the first 504 sessions.

## Funding

Apply to each of increment and event. Treat unused capacity to 95% as a sixth source with a neutral forecast. Hold SLV and GSG targets fixed in this step. A source can transfer up to 20% of its weight toward destinations with a better score. Demand equals the positive part of six times the destination-minus-source difference less 0.10, capped at one. Divide by the greater of one or total demand per source. Test complete transfers or only sales to cash. Cross each with exact targets or the 1.5-point drift filter on defense and commodity funds only. Give SMH and QQQ priority within the 95% budget. Add both defense-only filter controls. These are 26 proposals. The controls may qualify under the same criteria. Include a comparison with each immediate parent. Every result is development only.
