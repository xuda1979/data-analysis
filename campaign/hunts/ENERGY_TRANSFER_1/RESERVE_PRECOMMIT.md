# Follow-up experiment on commodity shocks and idle allocations

Exploratory follow-up, 2026-12-23. The first experiment failed. Its chosen
rule underperformed outside 2020 and shifted too much into winter gas.
Looking at the reused 2017+ history showed that the benchmark's winter
gas block earned very little outside 2020, in contrast to training.
That observation influenced this design. No inference here is on fresh data.

## Fixed rule before scoring

The experiment separates two jobs that were in conflict in the first run.
Allocate the unused winter capital to the most productive *block*, then
give the independent sleeves first claim on any capital withheld for
shock risk. A rise in oil risk does not require taking additional gas risk.

1. Use the identical benchmark and costs. Freeze the non-energy reserve at
   10% (all except the first five names), internally proportional to the
   incumbent. In Apr–Oct put 30% into gas and 60% into oil. Give the gas
   block to the summer sleeve. In Nov–Mar put 5% in year-round gas,
   85% in oil. Keep oil in the incumbent proportions. This replaces
   continuous cross-asset risk compensation with separate limits.
2. Each day measure the 10-observation RMS of positive-price log Brent/WTI
   changes and log Henry Hub changes from the same pinned files,
   using only dates at least 7 calendar days old. Each sector keeps
   min(1, threshold/RMS) of its weight. Oil threshold .03, gas .05,
   roughly 1.6 times the earlier scale estimates. Give any remaining
   allocation to the reserve in its existing proportions. No fitting,
   stop losses, event dates, leverage or return substitution.
3. V omits the shock adjustment. P offsets the adjusted target (including
   seasonal assignment) by half a year, using lagged risks from then.
   N permutes the adjusted sector budgets together across dates with
   seed 20261223. These are diagnostic and never investable candidates.
4. Same performance, placebo, exclusion and confidence gates as the first
   study. Report the doubled-cost and 14-day versions and all year deletions.
   Also report cutoffs scaled together by 0.75 and 1.25 and a no-calendar
   control using the first five incumbent proportions for the 90% bucket.
   No benefit from selecting the best sensitivity may be claimed.
   Show a 97.5% interval as a two-experiment sensitivity. Neither that
   interval nor the 95% one accounts for development on reused history.
