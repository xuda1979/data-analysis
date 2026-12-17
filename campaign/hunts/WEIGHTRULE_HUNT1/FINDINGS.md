# FINDINGS — WEIGHTRULE_HUNT1 (allocation-RULE change: HRP vs the IS-SR argmax)

**Date:** 2026-11-26. Pre-registered spec: `FINDINGS_PRECOMMIT.md`, sealed
2026-11-26 at sha256 `ed807b9743df8ccb8d2a3af5157553185ecb3bb1dbc887185ecc7db89ac2a121`
(270 lines), amended pre-measurement to
`239d4f524299da033a86d8f6a87bd319c4b7c1e55fdf823aded8172d7e7418c5`
(§10 A1/A2, both written before any gate statistic existed). Single frozen run:
`work/run_hunt.py` sha256
`bfed19ba4d4942ddb8bdaec7626567158344c3187492bbaa18bd1050c89da6e9`.
Outputs: `work/arm_results.json`, `work/run_stdout.txt`.

---

## VERDICT: NEGATIVE — G2 and G6 fail; run INVALID (gate family non-discriminating).
## Champion unchanged. No promotion.

Per the sealed decision rule (§5): G-1 AND G0–G7 all pass AND M not DEGENERATE
→ POSITIVE. Otherwise NEGATIVE → DEAD_IDEAS row 81. **Additionally**, if any
null draw reaches +0.15 OOS dSR → gates non-discriminating → run **INVALID**,
recorded NEGATIVE, no promotion. That branch fired:

- **G6 FAIL (validity, binding):** max over the 200 seeded Dirichlet(1_11) null
  draws of OOS dSR = **+0.502914**, against threshold < +0.15, with
  **38 of 200 draws ≥ +0.15**. M's own OOS dSR (+0.318405) sits at empirical
  null rank **5/200** (p_emp 0.025). A static random allocation vector beats the
  +0.15 bar 19% of the time, so the sealed gate family cannot distinguish HRP
  from allocation luck. The result is void by construction.
- **G2 FAIL (independent, substantive):** full-window CAGR sacrifice
  = **4.218 pp** (23.861% → 19.643%) against threshold ≤ 0.5 pp. Even had G6
  passed, M would be NEGATIVE: the OOS Sharpe gain is bought with ~4.2 pp of
  annual compounding.

Both fail independently, so the verdict is not sensitive to the G6 ordering.

---

## 1. Gate table (single frozen run)

| gate | measured | threshold | verdict |
|---|---|---|---|
| G-1 identity | max\|book(committed relw) − champion CSV\| = **6.870e−16** | < 1e−12 | PASS (fail-closed honored) |
| G0 drawdown windows | 3/3 strictly better (E1 −0.030375 vs −0.033048; E2 −0.021207 vs −0.032517; E3 −0.023104 vs −0.027620) | ≥ 1 of 3 | PASS |
| G1 OOS dSR(M) | **+0.318405** | ≥ +0.15 | PASS |
| G2 CAGR sacrifice | **4.2183 pp** | ≤ 0.5 pp | **FAIL** |
| G3 MDD(M) | −0.030375 (champ −0.033048) | ≤ champ + 1 pp | PASS |
| G4 incremental cost | 6.3206e−05 = 6.3 bp/yr | ≤ 50 bp/yr | PASS |
| G5 max rolling-252 incremental cost | 0.00015582 = 15.6 bp | ≤ 75 bp | PASS |
| G6 null validity | max **+0.502914**, mean −0.056243, p95 +0.235896, **38/200 ≥ +0.15** | max < +0.15 | **FAIL** |
| G7 anti-degeneration (M−V OOS dSR) | **+0.389554** | ≥ +0.05 | PASS |
| DEGENERATE | False, max\|w_M − 1/k\| = 0.090909 | < 0.02 | not degenerate |

**VERDICT: `INVALID_G6_NULL_NOT_DISCRIMINATING`** (all gates pass = False).
Post-run: all 12 sleeve sha16 pins unchanged; champion CSV `a8ed233bd0f6fd5d`,
weights `2b0f5fbc43113149` unchanged.

---

## 2. Book table (report-only for non-M arms)

| arm | full SR | CAGR | MDD | IS SR | OOS SR |
|---|---|---|---|---|---|
| champion | 3.784489 | 23.861% | −3.3048% | 4.194839 | 3.657593 |
| **M (HRP, primary)** | **3.806898** | **19.643%** | **−3.0375%** | 3.881051 | **3.975997** |
| V (inverse-vol, G7 twin) | 3.650242 | 22.674% | −3.4045% | 4.001053 | 3.586443 |
| W (equal weight) | 3.778666 | 22.775% | −3.0016% | 4.034400 | 3.739348 |
| D1 (HRP on full panel, leakage) | 3.628984 | 21.252% | −3.1530% | 3.953194 | 3.616421 |
| D2 (Sortino SLSQP fit) | 3.700591 | 23.162% | −4.0084% | 4.178120 | 3.537089 |

M's rolling-252 SR minimum: 1.7090. brwt share M 0.131900 vs champion 0.321701.

**Reading of the arms.** Every static vector loses full-window SR to the
champion except M (+0.0224) and W (−0.0058); M is the only arm that beats the
champion OOS. M's IS SR is *lower* than the champion's (3.881 vs 4.195) exactly
as §8 limitation 2 predicts — the champion is the feasible IS-SR argmax, so an
IS gain would have been a bug. D1 (same rule, all-rows fit = leakage) is worse
OOS than M on every metric: the IS discipline is doing real work, and the
leakage arm does not rescue the family. D2 (alternative objective, Sortino)
does not beat M on any metric and would itself fail G2/G6.

**Where the OOS gain comes from.** M is 4-of-19 calendar years better than the
champion (2021, 2023, 2024, 2025) and worse in the other 15, which is precisely
a low-correlation estimation-error trade, not a regime call. The G0 advantage is
partly mechanical per §8 limitation 9: M holds 0.132 in the brwt block versus
the champion's 0.322, so it holds less of whatever fell hardest — the three
worst champion episodes are all brwt-heavy (brwt pairwise corr 0.836/0.702/0.823
in the panel).

**G7 verdict on the mechanism.** M − V OOS dSR = +0.3896 means inverse-vol parity
does *not* deliver the gain: the edge is the hierarchical clustering (single
linkage on the correlation-distance tree), not naive per-sleeve risk scaling.
That is the one genuinely non-trivial positive in this run.

---

## 3. Why the family still closes (G6 in plain terms)

A static, parameter-free rule fitted once on 2009–2016 returns and then held for
a decade is highly constrained. But the null proves the *magnitude* of the OOS
gain is not scarce: a uniform random simplex point, projected through the same
invariants, reaches +0.15 OOS dSR in 38 of 200 draws. That is what a
low-correlation sleeve pool with a 10-year evaluation window looks like — any
allocation that tilts away from the 2016 argmax benefits. In other words the
measured +0.318 is real in this sample but is not separable from the allocation
draw at the sealed bar. Reporting it as an edge without this control would be
exactly the overclaim the campaign law forbids.

Combined with G2, the substantive conclusion is the mirror image of
META_LABEL_HUNT1: **the champion's CAGR engine is what every lawful static
re-allocation has to pay for, and HRP pays ~4.2 pp of it.** The three arms in this
campaign that beat the champion on a risk metric (M here; META_LABEL M there)
all do so by de-weighting the high-correlation carry block that produces the
compounding.

---

## 4. Amendments (pre-measurement, disclosed in seal §10)

**A1 — PROJ step-2/3 composition.** First execution of `run_hunt.py` reached D2
and raised `AssertionError: PROJ brwt share`. Diagnosed without reading any gate:
§4.5 steps 2–3 run the canonical builder's two cap passes once in order, and
`cap_block(NG)` redistributes its excess pro-rata over every non-NG sleeve
*including* the brwt block, pushing brwt back over 0.30. The champion's own
committed brwt share is 0.3157 for exactly this reason. Fix: iterate steps 2–3
to a fixpoint (max change < 1e−15, ≤ 200 iters, else fail closed), then run the
step-4 water-fill once. Invariants govern rather than pass count; no threshold,
arm, window, null, tolerance or decision rule changed. The alternative — relaxing
the brwt assert to 0.3157 — was rejected as a threshold change.

**A2 — Panel characterization.** Run-time recomputation on the verified
1809-row panel gives mean off-diagonal |corr| **0.1070** (seal §4.3 quoted 0.075,
computed on the pre-complete-case panel); brwt 0.836/0.702/0.823, C5ng/C5ngsum
0.572, cond 86.1 all reproduce. Report-only.

---

## 5. Measurement provenance (crash and reproduction)

The run before the final one read the complete gate table and then crashed in a
reporting-only line (`KeyError: 'is_sr'` — `champ_book` lacked the key). No
computed value was affected. To make the repair checkable rather than trusted,
the observed read was preserved verbatim in
`work/PREFIX_MEASUREMENT_RECEIPT.txt` *before* the fix, and the final run was
required to reproduce it bit-identically. It did, on every gated quantity:

| quantity | pre-fix receipt | final run |
|---|---|---|
| G1 | 0.3184047390012732 | 0.3184047390012732 |
| G2 | 0.04218259521687129 | 0.04218259521687129 |
| G6 max | 0.5029140500812268 | 0.5029140500812268 |
| G6 n≥thresh | 38/200 | 38/200 |
| G7 | 0.3895540943220759 | 0.3895540943220759 |
| G-1 | 6.870e−16 | 6.870e−16 |

The qualifying question — did the fix change the measurement? — is answered no.

---

## 6. Registry

- DEAD_IDEAS row **81** (`WEIGHTRULE_HUNT1`), status `dead` (NEGATIVE).
- Seal retained at its amended hash; the original 270-line hash is recorded in
  `work/run_hunt.py` as a comment and in this document's header.
- Fitting panel, null seed 20261126 and the projected/unprojected vectors are
  reproducible from `work/arm_results.json` + the pinned inputs; nothing else
  on disk is needed.

## 7. What a successor hunt would need

Per §8 limitation 1, this closes *this* configuration only (HRP, single linkage,
IS fit, this pool). A different linkage (average/ward), a minimum-variance or
max-diversification arm, or a walk-forward refit is a different rule and needs
fresh pre-registration — with the same G6 null and the same CAGR gate, because
that pair is what this run established is binding. A variant that also repairs
the CAGR tax (e.g. HRP on the non-carry sleeves with the champion's carry block
held at committed weights) is the most obvious untested direction and is
explicitly *not* covered by this seal.
