# NEWASSET_AXIS_1 — report-only bound on a DISJOINT new-asset-class ETF axis reachability

**Status: `REPORT_ONLY_NOT_A_HUNT`.** No seal, no `FINDINGS_PRECOMMIT.md`, no candidate
weight vector entered into the book, no gate statistic on any tradeable rule. This exists
solely to test the remaining feasibility question the DEAD_IDEAS/FRONTIER_BOUNDS frontier
left open:

> Every rule-change family on existing on-disk data is measured-closed (static-add, static
> reallocation, meta-label both activations, rebalance-tilt), and the broad keyless 20-ETF
> axis is report-only closed (FRONTIER_BOUNDS_3). **Before spending a sealed cycle, does a
> DISJOINT new-asset-class ETF universe (convertibles-adjacent debt, EM/PCY debt, JNK, MUB,
> AGG/BND, US sectors, commodity breadth, currencies, MLP/infra/REIT) carry orthogonal
> information the 13 champion sleeves do not — reachable by a *causal* rule under the sealed
> gate family G1 (OOS dSR ≥ +0.15) @ G2 (full-window CAGR sacrifice ≤ 0.5pp)?**

The answer computed here: the hindsight static oracle **clears G1** (+0.198933 at exactly the
0.5pp G2 budget), but the picks are `XLK + XLU` — US sector equity, the beta the champion
already carries — and **every causal rule collapses**: the lawful IS-only-fitted static blend
delivers only **+0.0558** OOS at +0.739pp cost (G1+G2 fail); the strict-T+1 trend-tilt grid
pays ≥0.94pp CAGR at even its smallest mass (0.05) so **no causal cell meets G2 at all**; the
scrambled-flag negative control lands at −0.3856. The seam is **causally closed**.

Date: 2026-11-30. Goal `acf655b0-c0fe-4f4c-926b-d16302e4ee8c`.

---

## 1. Why this probe was needed

The frontier map after FRONTIER_BOUNDS_1/2/3 and the hunt-side closures (WEIGHTRULE,
CARRYBLOCK_ALLOC, META_LABEL×2, REBALANCE_RULE, BOOK_REWEIGHT_ORACLE) leaves **one** open
direction: a genuinely new *data* axis. On this machine the data-exposure registry's
"never-touched" axes are mostly unusable — options are forward-only (CBOE harness
PROTOCOL-HOLD until ≥60 panel dates ~Dec-2026), the twelvedata 291-stock panel is empty
(data lives on the original Mac; ~11,684 raw files missing), explicit-vintage ALFRED needs an
absent `FRED_API_KEY`, and COT / FRED-macro / vol-surface / overnight-intraday are already
DEAD (rows 42/43/57/58/64…). The one **keyless-reachable, genuinely unfetched** axis is a
*disjoint* set of new-asset-class ETFs (none is a champion sleeve, none is in the BB3 20-ETF
set). This probe asks whether that axis is causally capturable: a lawful hunt or a
hindsight artifact.

---

## 2. Method

`work/fetch_new_etfs.py` pulls 41 disjoint tickers via the keyless Yahoo v8 path
(`world_trader.sources.eod.daily`, `JsonClient`); 32 fetch, **30 have a full window**
(inception ≤ 2008-03-31). The 9 intl/EM tickers that failed were transient network errors
after 3 attempts and are not needed — intl equity is already carried by VEA/VWO/EEM/EWJ.
The 30-symbol universe: AGG, BND, DBA, EMB, EWG, FXA/FXB/FXE/FXF/FXY, GSG, IGF, JNK, MUB,
PCY, REM, UNG, USO, VNQ, XBI, XLB/XLE/XLF/XLI/XLK/XLP/XLU/XLV/XLY, XME.

Book return series `MV` is `(N, 31)`: column 0 = champion daily return (pinned
`GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv`, 4806 rows), columns 1..30 = the ETFs' daily
returns, all aligned on the champion calendar. Conventions identical to BB3: SR =
mean/std(ddof=1)·√252; CAGR = exp(252·mean(ln(1+r)))−1; OOS = 2017-01-02..2026-08-28;
IS < 2017-01-01; cost 6.4e-4 one-side on |ΔW|; gear 1.0.

**Construction identity (G-1 style).** With ETF mass `s_mass=0` the tilt reduces to the
champion exactly: `max|net − champ| = 0.00e+00` (exact). Confirms no off-by-one in the
blend/cost path.

**Arm ladder (one frozen script run, `work/new_asset_probe.py`):**

1. **Static 30-ETF SLSQP oracle** — maximise OOS SR over `w ∈ [0,1]^30, Σ=1`, constraint
   `CAGR ≥ base_cagr − 0.5pp`. Pure hindsight feasibility bound (not a tradeable rule).
2. **IS-only-fit static SLSQP** — same objective fitted on IS, scored honestly OOS (the
   lawful static blend).
3. **Strict-T+1 MA-trend tilt grid** — `above = level > level.rolling(lb).mean()`, signal
   lagged one day (`v=[0,v[:-1]]`), tilt `s_mass` into currently-"above" ETFs (equal-weight
   within the gate), turnover charged on |ΔW|. Grid `lb∈{100,150,200,250} × mass∈{0.05..0.40}`.
   Selection rule = max IS SR s.t. IS CAGR ≥ IS-base − 0.5pp.

Negative control: per-ETF time-scramble permutation of the gate vector (destroys trend
information, preserves marginal), mass 0.20. Champion sha re-checked unchanged after the run.

---

## 3. Feasibility oracle — the ladder collapses causally

| Rung | Rule | OOS dSR | full CAGR cost (pp) | G1 (+0.15)? | G2 (≤0.5pp)? |
|---|---|---|---|---|---|
| **30-ETF static oracle** | hindsight SLSQP | **+0.198933** | 0.500 | ✓ | ✓ |
| 30-ETF static **IS-fit** | lawful static blend | **+0.055800** | +0.739 | ✗ | ✗ |
| MA-trend, strict T+1 | best net cell lb250 m0.05 | **+0.012482** | +0.942 | ✗ | ✗ |
| MA-trend, G2-ok cells | — | **none** | all >0.5 | — | ✗ |
| negative control (scramble, m0.20) | — | **−0.385619** | +6.648 | ✗ | ✗ |

Static 30-ETF oracle weights: `CHAMP 0.9178 + XLK 0.0625 + XLU 0.0196` (all others ~0). It
clears G1 at exactly the 0.5pp G2 budget — but the entire edge is **US large-cap sector
equity (XLK tech + XLU utilities)**, i.e. equity beta the champion already carries, not an
orthogonal asset class. The **IS-only-fitted** version picks `CHAMP 0.9537 + EMB 0.0152 +
XLY 0.0128 + MUB 0.0090 + JNK 0.0044 + XBI 0.0039 + XLP 0.0009` and delivers only **+0.0558**
OOS at a 0.739pp cost (both gates fail). The oracle's edge does not survive causal selection.

**Strict-T+1 trend tilt collapses.** Every cell's full-window CAGR sacrifice is **≥0.94pp**
— even the smallest mass (0.05) pays 0.94–1.15pp, more than the 0.5pp G2 budget — so **no
causal cell is G2-ok**, hence `best_causal_g2ok = ∅`. The best *net* OOS dSR is +0.0125
(lb250 m0.05) and it costs +0.94pp. Larger masses go OOS-negative fast (m0.20 ≈ −0.17..−0.25,
m0.40 ≈ −1.0..−1.14). The cost is structural: the tilt churns the low-turnover champion (4.2
bp/yr baseline) into a book that pays the 6.4bp turnover on every gate flip, and the trend
signal has no OOS return to offset it.

**Negative control confirms degeneracy.** Scrambling the gate vectors in time yields
**−0.3856** net OOS dSR at +6.65pp CAGR cost — the tilt machinery destroys value; any small
positive must come from genuine (absent) trend information, not the mechanics.

---

## 4. Reachability verdict

- The 30-ETF new-asset-class axis is **genuinely new** (not in any champion sleeve, not in
  the BB3 set) and its **hindsight** static oracle clears G1+G2 (+0.1989 at 0.500pp).
- But the oracle picks **US sector equity (XLK+XLU)** — the champion's own beta class — not
  an orthogonal new asset class; the debt/commodity/FX/MLP classes contribute ~0 weight.
- **No causal rule** clears G1 while paying G2: the lawful static blend is +0.056 (G1+G2
  fail); every strict-T+1 trend cell pays ≥0.94pp CAGR (G2 fail outright); the scramble
  control is strongly negative.
- Therefore the disjoint new-asset-class keyless ETF axis is **causally closed at this
  config**, identical in shape to FRONTIER_BOUNDS_3 (broad ETF axis) — oracle reachability is
  pure hindsight; no lawful capturable edge.

**Conclusion: not a lawful hunt — no `FINDINGS_PRECOMMIT.md`, no sealed cycle, no DEAD row
(report-only, per the BB1/BB2/BB3 precedent). This is the last keyless-reachable new-data
ETF axis; the genuinely-new-data seam is exhausted on this machine's accessible data.**

---

## 5. Universal transfer bound — is the seam *mathematically* even openable?

To separate "no keyless ETF clears the gates" from "the gate family is impossible for *any*
overlay", `work/transfer_bound.py` derives the minimum standalone overlay profile needed to
clear G1 at G2. For a new stream with full-window Sharpe `s_n` at correlation `ρ` to the champ,
the two-asset max-Sharpe bound `SR_max² = (s_c²+s_n²−2ρ·s_c·s_n)/(1−ρ²)` with `s_c=3.66` (OOS)
gives the frontier of required `s_n` per `ρ`:

| ρ to champ | min `s_n` to reach G1 (G2-constrained) | analytic UB |
|---|---|---|
| −0.2 (realistic long-only floor) | **0.75** | — |
| 0.0 | 1.50 | — |
| +0.4 | 3.0 | 0.49 (UB<need → G1 unreachable there) |

In the realistic regime (`s_n ≤ 0.941` best honest engine on disk, `ρ ≥ −0.2` long-only
blend floor), the best G2-ok blend reaches **OOS dSR +0.2336 at ρ=−0.2, s_n=0.75, w=0.22,
sac −2.06pp** → **`realistic_g1 = True`**. So the gate family is **not mathematically
impossible**: a stream with SR≈0.75 at ρ≈−0.2 would clear G1 *and* add CAGR. The question
becomes purely empirical: does such a stream exist in the reachable data? Identity control
`identity_w0_abs_diff = 0.0`. Degenerate synthetic corners (s_n=3.0, ρ=−0.6, dSR +3.65) are
reported separately and flagged fantasy.

---

## 6. Universal real-stream provenance scan — does *any* reachable stream qualify?

`work/real_stream_scan.py` applies the G2-constrained hindsight blend oracle to **every real
return stream on disk** (zero network): 42 engine sleeves, 21 panel ETF/index JSONs, FRED
level CSVs. A `legit_stream` guard rejects level/sparse masquerades (zero_frac>0.20, annvol
outside [1%,150%], <50 distinct values, >1% days below −50%). **111 streams survive the
guard.** Each stream is tagged by provenance so a survivor only counts toward a *real* seam if
it is genuinely new and lawful:

| Provenance | n | Meaning |
|---|---|---|
| DEAD_ARTIFACT | 1 | XGB1y deploy = DEAD_IDEAS row 13 (pathological +4.3 SR) |
| ALREADY_IN_BOOK_ETF | 19 | panel SPY/HYG/QQQ/… — champion's own beta / BB3 set |
| NO_VINTAGE_FRED | 57 | raw FRED macro levels — current-view, no explicit vintage |
| EXISTING_SLEEVE | 29 | sleeve library, already exhausted (DISCOVERY §4.1/§4.6) |
| FLIP_BUG | 5 | L/S sign-artifact sleeves (DISCOVERY §4.3) |

**6 raw G1 survivors; 0 are LAWFUL_NEW.** The 6 survivors are exactly the known
artifacts/already-closed streams: XGB1y (dSR +2.349, DEAD artifact), PANEL SPY (+0.1735),
PANEL HYG (+0.1660), PANEL QQQ (+0.1577) — all already-in-book ETFs; FRED GASREGW (+0.1553,
non-vintage); SLV Multi_Strategy_SharpeW (+0.1504, existing sleeve). None is a genuinely-new
lawful reachable source. **Verdict: FULLY-CLOSED.**

---

## 6b. Non-return-stream axes: all on-disk positioning data already measured-DEAD

The return-stream scan (§6) cannot cover *positioning* (non-return) data. An inventory of
the on-disk hunt data dirs confirms every genuinely-new positioning axis is **already
sealed-hunted and closed** in `DEAD_IDEAS.csv`:

| Axis | Source dir | DEAD row status |
|---|---|---|
| 13F manager-concentration crowding de-risk | `F13F_CROWDING_HUNT1/data` | DEAD — first-stage environment-stability FAIL (p_first 1.6e-06 vs alpha 0.05); 13F state does not absorb the champion's block-non-stationarity; fail-closed, no overlay measured |
| COT positioning fade / follow / cross-section | `tools/quant/hedge_fund_strats/data_cot` | DEAD ×3 rows — SR −0.58..−1.15 all configs; best follow 0.287; lookahead-control flips sign = noise |
| KW term-premia (THREEFYTP10) trailing-z de-risk | `KW_TERMPREMIA_HUNT1/data` | DEAD — all arms FAIL G2 (2.83–3.88pp sacrifice, 5–8× over); A/C also fail G1; MDD window never overlapped |
| TVP-VECM credibility-gate pairs | `TVPVECM_HUNT1/data` | DEAD — gate blocks 98% of entry signals; B sleeve SR 0.40 vs A 0.92 |

So the non-return-stream new-data surface reachable on disk is **exhausted too**: every such
axis carries a sealed-hunt NEGATIVE verdict. Combined with §3–§6 (every ETF axis causally
closed; every real return stream non-lawful-new; universal bound shows only a SR≈0.75 @
ρ≈−0.2 stream would work, none reachable), the accessible-data frontier for this gate family
is **fully closed**.

## 7. Artifact inventory (sha256)

| Artifact | sha256 |
|---|---|
| `work/fetch_new_etfs.py` | `c84cad2bab4a829418c7075e1e3910eccaf554812edf59432a340a1a292ef372` |
| `work/new_asset_probe.py` | `f9e010c4a1f8b37d4b117caf09c95043465479a221d5ddedf620d435376a6311` |
| `work/new_asset_probe.json` | `36796f38ae449b07aaa96f597ce39b61c9f020339eb311518df90cdb82e92aa3` |
| `work/new_etf_panel.json` | `d154dfaf7d3b664a6051ad7f8e6e8dd8100f00e5b87f14b4404619fd56d3ca9b` |
| `work/transfer_bound.py` | `d2c7a5efc8c3f9f9c53b7d5d9d455b709b778b38348c5391b8640495e6a985a4` |
| `work/transfer_bound.json` | `61f762400d7481d6b2606fe72e23e20abb996c6da5658e55336f32665fc97d2e` |
| `work/real_stream_scan.py` | `bb73a5f293fda3f77fb98a6b3e732944a1dd81f03a9c01fc0b95a376a412ffc6` |
| `work/real_stream_scan.json` | `efd44f959ff6b64f73f265e6ba81ca09968379ef747026b073fe974b8ceff008` |

Champion baseline `campaign/results/GOAL100_RAWEW13v2_WEIGHTED_GEAR16_daily.csv`
sha256 `a8ed233bd0f6fd5dad4056fda8fbd4cdde10d87ca4886c104c25b93c8014fbf4` — re-verified
unchanged after the run.

Reproduce: `.venv/bin/python campaign/hunts/NEWASSET_AXIS_1/work/new_asset_probe.py`
(≈60 s). Identity control `max|net−champ|` must print `0.00e+00`; verdict must print
`CAUSALLY-CLOSED`.
