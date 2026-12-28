# Reserve diversification under shock

Fourth and final exploration on this panel, 2026-12-23. All three previous
runs were inspected. In the third, the capital sent to the residual basket
could exceed 60% of the portfolio and was distributed in proportion to
drifting NAV. A few large differences of both signs in March and April 2020
were linked to the reserve. The return and Sharpe intervals both crossed
zero. This motivated one design change to the allocation of released capital
and a smaller risk cut. This is post hoc research.

## One fixed rule

Use the third experiment with the following changes.

1. Keep the base 10% reserve in its existing proportions. When exposure is
   cut, the released fraction goes to a separate reserve portfolio fixed
   in the proportions of the champion's initial weights for the six
   remaining live strategies. This limits dependence on historical winners
   without a separate model or inverse-volatility fit.
2. The largest permitted risk cut is half of an energy block. This
   bounds the size of the transfer and keeps some exposure to rebounds.
   Use the same schedules, observation delays and thresholds. No changes
   to the incumbent, capital constraints, scoring or fixed inputs.
3. Same gates and controls as experiment three. Confidence intervals
   use paired blocks of 5, 21 and 63 dates. Include 21-row intervals
   with tail .025/8 to cover four primary arms and two outcomes.
   Report split at 2017, individual years, ex-2020, doubled costs, 14-day
   delay and both separate ablations (only the floor, only the reserve).
   Do not promote a sensitivity. Complete the study after this test.
   No result on these dates establishes performance in fresh data.
