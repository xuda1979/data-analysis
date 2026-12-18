# REBALANCE_RULE_HUNT1 — in-book rebalance-tilt power family: terminal verdict

**Status: SEALED, EXECUTED, INVALID-but-NEGATIVE. No promotion, no champion
change.** This document records the verdict of the already-run sealed hunt from
its committed artifacts (`work/arm_results.json`, `work/run_stdout.txt`,
`FINDINGS_PRECOMMIT.md`). **No new measurement was run to produce this file.**
It closes the documentation gap for a hunt whose seal + executed results + DEAD
row existed but which lacked a terminal `FINDINGS.md`.

## 0. What was tested

The champion's daily book construction is exactly a multiplicative NAV-drift
tilt on the committed relw weights:

    w_i(t) ∝ relw_i · x_{i,t},    x_{i,t} = nav_i(t-1) / mean_j nav_j(t-1)

The **exponent** `p` on `x` was the untested lever:

    w_i(t) ∝ relw_i · (x_{i,t})^p

- `p = 1` is the champion **exactly** (G−1 identity);
- `p = 0` is constant-mix (hold w ∝ relw fixed);
- `p < 0` is anti-drift (tilt against in-book winners).

Row-normalisation, gross scaling, FULL `|dW|` @ 6.4 bps cost and margin are
identical to the champion for every `p`. Seam-audit confirmed DEAD_IDEAS rows
1–82 contained no rebalance-mechanics / constant-mix / drift-exponent row.

## 1. Provenance (sealed, fail-closed)

- Seal sha256 `bf99454617b604f3164fd4b0428a2606c10e9d7500a363045fc4b77643c90070`
  — **MATCH** at run time ("measuring against the sealed spec").
- Run-time pins: **14/14 GREEN** (champion daily `a8ed233bd0f6fd5d`, weights,
  and the 12 frozen sleeve sha16 all verified fail-closed).
- `run_hunt.py` sha256[:16] `04f1eb4fbd1fceae` (executed); display-only KeyError
  after `json.dump` (`gate_pass` vs `gates_pass`) repaired post-measurement with
  executed artifacts preserved (`run_hunt_executed_5bc26e86.py` same sha,
  `arm_results_executed_5bc26e86.json` sha256 `343ec069…`), re-run byte-identical
  (deterministic).
- G−1 identity: `max|p=1 book − champion CSV| = 6.870e-16` (thr 1e-12) **GREEN**
  — identical to CARRYBLOCK_ALLOC_HUNT1 and META_LABEL, i.e. the same frozen
  machinery.
- Window 2008-03-31..2026-08-28 (4806 rows; IS 2286 / OOS 2520); live sleeves
  11/12 (CFX4 relw pinned 0).

## 2. Full P-grid (OOS dSR vs champion)

| p | full SR | ann % | MDD % | OOS SR | OOS dSR | IS ann % | IS-feasible |
|---|---|---|---|---|---|---|---|
| 0.00 | 4.145716 | 20.0235 | −3.9073 | 4.124543 | **+0.466951** | 17.200 | False |
| 0.25 | 4.093461 | 21.3519 | −4.1110 | 4.056361 | +0.398768 | 18.014 | False |
| 0.50 | 4.007772 | 22.4220 | −4.0046 | 3.945166 | +0.287574 | 18.805 | False |
| 0.75 | 3.900042 | 23.2413 | −3.6981 | 3.805672 | +0.148079 | 19.558 | False |
| **1.00** | **3.784489** | **23.8610** | **−3.3048** | **3.657593** | **0.000000** | **20.262** | **True** |
| 1.25 | 3.674672 | 24.3358 | −3.5859 | 3.519237 | −0.138356 | 20.911 | True |
| 1.50 | 3.578195 | 24.7084 | −3.8734 | 3.400282 | −0.257310 | 21.504 | True |
| 2.00 | 3.429818 | 25.2543 | −4.3126 | 3.224496 | −0.433096 | 22.531 | True |
| −0.50 | 4.031593 | 16.9491 | −2.6071 | 3.974392 | +0.316800 | 15.529 | False |
| −1.00 | 3.558894 | 14.4196 | −2.8331 | 3.336464 | −0.321129 | 14.002 | False |

**Champion (p=1.00):** SR 3.784489, ann 23.8610%, MDD −3.3048%, OOS SR 3.657593,
TO 4.1917 bp/yr. `family dominance (OOS dSR ≥ +0.15 & G2 pass) = EMPTY`.

The OOS dSR is **monotone in p**: every `p` that beats the champion OOS dSR
(`p<1`) is IS-infeasible under the sealed selection rule (IS ann ≥ 20% floor:
p0 17.20%, .25 18.01%, .50 18.81%, .75 19.56%, −.50 15.53%, −1 14.00%) — they
give up too much annual return. Every `p≥1` that is IS-feasible **loses** OOS
SR.

## 3. Sealed-arm gates

**M1 (p=1.00 — the champion is the IS-SR argmax under the sealed IS rule):**

- G0 n_better = 0/3 → **FAIL**
- G1 OOS dSR = +0.000000 (< +0.15) → **FAIL** (pure identity)
- G2 −0.0000pp → PASS · G3 −3.3048% → PASS · G4 0.0bp · G5 0.0bp → PASS
- G6 P = +0.419560, N = −3.150733 (P ≥ +0.15) → **FAIL**
- G7 dSR(T−V) = −0.466951 (< +0.05) → **FAIL**
- **ALL GATES: FAIL**

**M2 (p=1.25 — the only non-identity IS-feasible candidate):**

- G0 1/3 → PASS · G1 OOS dSR −0.138356 → **FAIL**
- G2 −0.4748pp PASS · G3 −3.5859% PASS · G4 0.6441bp · G5 1.7693bp → PASS
- G6 P +0.419560 (≥ +0.15) → **FAIL** · G7 −0.605306 → **FAIL**

## 4. Verdict

`INVALID (P passes G1 -> gates not discriminating); recorded NEGATIVE, no
promotion.` The placebo arm P (time-reversed tilt) posts OOS dSR **+0.419560**
and the zero-information constant-mix V posts **+0.466951** — both "beat" the
+0.15 G1 bar with **no causal drift direction**. For pure tilt-*magnitude*
changes at this config, OOS-SR-vs-champion is **not a valid discriminator**: the
family's natural OOS-SR spread swamps the bar. Under the sealed rule the hunt is
void and recorded NEGATIVE.

The one report-only near-lever, `p=0.75` (OOS dSR +0.148079, 0.002 shy of the
bar; ann sacrifice 0.620pp G2-pass; MDD −3.6981% G3-pass; turnover −19%), is
IS-infeasible (IS ann 19.558% < 20%) and would still be voided by G6. Selecting
it would require a separate operator-signed ann-floor-feasible SR-max policy
pre-registration (seal §4.4) — out of scope for this hunt.

**Disposition: the in-book rebalance-tilt EXPONENT family is CLOSED at this
config** (this sleeve pool / DDCON IS-SR weights / gear 1.0 / IS ann ≥ 20%
floor). Recorded as DEAD_IDEAS row 84 (status `dead`). This doc adds the
missing terminal narrative; the sealed numbers above are the committed
`work/arm_results.json` values verbatim (deterministic re-run byte-identical).
