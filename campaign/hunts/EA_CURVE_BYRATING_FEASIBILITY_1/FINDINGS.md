# EA_CURVE_BYRATING_FEASIBILITY_1 — report-only orthogonality screen on the EA yield curve *by rating* (credit-spread) cell

**Status: `REPORT_ONLY_NOT_A_HUNT` — cell CLOSED. No seal, no
`FINDINGS_PRECOMMIT.md`, no candidate weight vector, no gate statistic on a
tradeable rule, no champion change.** Data-only feasibility / orthogonality
screen — same lawfulness class as the DISCOVERY §9.4 EA AAA-curve screen and the
`EA_SHORTRATE_BOP_FEASIBILITY_1` screen — **not** a strategy measurement under
#147/#148.

## 0. Why this exists

DISCOVERY §9.3 listed "EA curve by rating" as one of the ECB Data Portal
candidate axes. The plain AAA curve *slope* was already closed on orthogonality
in §9.4 (DEAD row 96). The distinct information in the *by-rating* cell is the
**credit spread** — all-ratings yield minus AAA yield — a credit-risk dimension
that is neither information-identical to the slope nor covered by any prior
closure. This doc closes it.

## 1. Reachability (pinned-IP egress; system resolver sinkholed)

System resolver flaps to the global sinkhole (`198.18.0.0/15`), so default-DNS
paths fail. Public DNS resolves the portal to `80.90.16.29`; all fetches used
`curl --noproxy '*' --resolve data-api.ecb.europa.eu:443:80.90.16.29` (HTTP 200),
the same direct-egress path `ecb_curve_dl.py` uses. Key format
`YC/B.U2.EUR.4F.G_N_{A,C}.SV_C_YM.{SR_2Y,SR_10Y}` (`G_N_A`=AAA, `G_N_C`=all
ratings; `G_N_E` 404).

## 2. Data acquired (write-once receipts)

- `work/ecb_YC_G_N_A_10Y_full.csv` (sha256 `2179ec6a…`) — AAA 10Y spot, daily,
  5697 rows 2004-09-06..2026-12-16.
- `work/ecb_YC_G_N_C_10Y_full.csv` (sha256 `0d98693e…`) — all-ratings 10Y spot,
  same span.
- `work/ecb_YC_G_N_A_2Y_full.csv` (sha256 `66fb622e…`) — AAA 2Y spot.
- `work/ecb_YC_G_N_C_2Y_full.csv` (sha256 `f1340fe9…`) — all-ratings 2Y spot.
- Screen script: `work/screen.py` (reproduces every number below from the local
  receipts).

## 3. Screen — credit spread vs champion monthly return

`spread = (all-ratings yield − AAA yield)`, month-end levels (+0.554% mean 10Y,
+0.335% 2Y; sd 0.37/0.40). Overlap with champion monthly return n=222
(2008-03..2026-08).

| feature | contemp corr | next-month (signal→ret) |
|---|---|---|
| 10Y spread level | −0.1098 | −0.1312 |
| 10Y spread 1m change | +0.0553 | **+0.1597** |
| 10Y spread 3m change | +0.1651 | +0.0935 |
| 10Y spread z60 | −0.0355 | −0.0887 |
| 2Y spread level | −0.1053 | −0.1108 |
| 2Y spread 1m change | +0.0084 | +0.0662 |
| 2Y spread 3m change | +0.0739 | +0.0636 |
| AAA 10Y−2Y slope (already closed §9.4) | −0.1779 | −0.1865 |
| 10Y spread chg **residual** vs slope chg | +0.0569 | **+0.1611** |

The 10Y credit-spread **1-month change** is the strongest single predictor of
the champion's next-month return (+0.16), and it survives controlling for the
already-closed AAA slope (residual next-month +0.1611) — so it is *not* a slope
echo.

## 4. Stability and significance

- Split-half next-month corr: H1 **+0.1181**, H2 **+0.2617** (sign-stable,
  larger in the recent half).
- Full-sample +0.1597 at n=222 ⇒ ≈1.2σ under a zero-true-correlation null
  (2σ band ≈ ±0.134). After screening ~10 sub-cells this is not
  multiplicity-robust.

## 5. Disposition

Sign-stable but weak (~1.2σ, ~10-test multiplicity) next-month correlation
against the champion. Even taking +0.16 at face value, the §4.6 transfer bound
is *not* met: a stream needs SR≈0.75 at ρ≈−0.2 correlation to lift the champion;
+0.16 correlation is an order of magnitude short of the diversification benefit
required, and the sign is positive (co-moving, not hedging) so it cannot reduce
portfolio variance the way a negative-ρ stream would. The effect is also
credit-spread **mean-reversion** in month-ends, which the champion (equity
RAWEW13v2) does not trade. **CLOSED — no sealed hunt.**

**Recorded as DEAD_IDEAS row 100** (1-based data rows, header excluded; EA-AAA
slope is row 96, INCUBATOR 97, ETF 98, EA_SHORTRATE_BOP 99). Receipts
(`work/*.csv`, `work/screen.py`) retained as feasibility evidence only.
