# Execution experiment

Keep the five ETF Retest signals and the original matched ETF reference frozen.
Use one lagged target per trading day and one net order per symbol. The primary
comparison is both changes together against ordinary Retest. Also run each
change alone to separate the effects and retain every arm. Cross 7 and 14 bp
per side with one and two sessions of signal delay. The reference continues
to rebalance at a zero threshold with neither change.

## Order of operations

1. Start in cash. Apply the May 5, 2023 SMH split before today's decisions.
   Release settled proceeds and payments already due. Recognize ex-date income
   on carried shares in today's P&L, spendable only after the payment date.
   Use yesterday's NAV and yesterday's prices in today's physical share units.
2. Floor desired long shares independently, then subtract actual holdings.
   If total absolute desired change at prior prices is below 8% of prior NAV,
   discard the whole basket. This gate precedes **both** changes, including
   protected sales. Day one uses the gate but skips both changes. The final
   day always sells everything. Never carry unfilled instructions.
3. Protect all SMH and QQQ sales and all sales whose lagged target weight is
   exactly zero. For partial adjustment, sum the absolute prior-price dollars
   of all other legs, including buys, to get E. If E is positive, scale each
   of those legs by max(0, 1 − 0.04 × prior NAV / E), floor its absolute
   physical share count and restore its sign. The 4% residual comes from half
   the original gate. Rounding and cash limits can leave a larger gap.
4. Limit each buy to 103% of the prior physical price rounded down to cents.
   Reserve the sum of buy quantities times their limits, including fees.
   If settled cash falls short, floor each requested count times the ratio
   of settled cash to total reserve. Today's sales cannot finance these buys.
5. For deferral, let U equal the prior-price value of desired buys after
   step 3 minus submitted buys after step 4, S the prior-price amount of
   unprotected sales after step 3, and P the net value of earlier unsettled
   sales, excluding distributions. If S is positive, withhold from each
   unprotected sale the floor of its absolute count times min(1, U/S, P/S).
   The first positive withholding fixes a deadline at the earliest pending
   sale release. Further withholding cannot extend that deadline. On that
   day clear the deadline and disable withholding for that session, even
   if no order is due. Always net afresh against holdings. The deadline
   never forces stale trades. Today's fills play no part in eligibility.
6. Fill buys strictly below their limits and all sales at the close. Block
   net sales for four sessions before September 5, 2017, three until May 28,
   2024 and two thereafter. Charge fees on both sides. Track receivables
   and pending proceeds in equity. No shorts, borrowing or cash interest.

Reconcile each physical submission, fill and daily account path independently.
These are development comparisons only. No prospective session enters design.
