# Separating SMH exposure from timing

The incremental study reached 1.7042 development excess Sharpe but failed on drawdown and turnover. Its status is final. A breakdown using the original simulator found that SMH contributed 162.51 of 183.38 annual basis points of extra growth versus Retest. This motivates four diagnostic controls. They have no eligibility for selection. Preserve all 65 same-window variants and 24 shorter-window variants. These controls will use the same execution cross, prices and dated distributions on all 2,509 dates.

Begin at the first forecast close on January 4, 2019. Keep the prior targets unchanged. Treat unused space up to 95% as part of the allocation. Each diagnostic sets the SMH weight first and scales all other weights including that idle budget proportionally.

- Constant tilt. Transfer 5% of the remaining 95% budget excluding SMH to SMH. Use Retest proportions for the remainder. This is a simple control for persistent extra exposure.
- Lagged tilt. Add the trailing 63-session mean of the candidate's SMH weight minus Retest's SMH weight through the prior close to today's Retest SMH weight. Clip the result to [0, 0.95]. Use Retest proportions for the rest.
- SMH only. Use the candidate's SMH weight with Retest proportions for everything else.
- Without the SMH change. Use Retest's SMH weight with candidate proportions for everything else.

Include both Retest and the complete candidate. Reconcile all orders and daily ledger entries independently. Report the comparison even if a simpler alternative wins. These are rebalanced portfolios. Their growth changes do not add linearly. The four controls help explain a result selected on the same dates and cannot confer independent significance.
