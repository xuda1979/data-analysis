# RTMACRO_VINTAGE_1 — report-only reachability bound on the Philadelphia Fed real-time output vintage axis

**Status: `REPORT_ONLY_NOT_A_HUNT` — axis CLOSED. No seal, no `FINDINGS_PRECOMMIT.md`,
no candidate weight vector, no gate statistic on a tradeable rule, no DEAD row, no
champion change.** This closes a genuinely new keyless axis the frontier left
unpublished: the **point-in-time vintage structure** of US real output (RTDSM),
which is distinct in kind from every closed axis (levels, curve echo, sentiment,
inventory, positioning, filings, weather, port throughput) because it measures
*how the macro data itself is revised*, not the data.

## 1. Data (acquired, write-once)

- `work/ROUTPUTQvQd.xlsx` — Philadelphia Fed RTDSM quarterly real-output vintage
  matrix. Rows = reference quarters 1947Q1..2026Q3; cols = vintages
  1965Q4..2026Q4; cell (refQ r, vintage v) = the print for r as known at v
  (advance lag ≈ 1 quarter). 245 vintages parsed (1965Q4..2026Q4).
- Analysis runs on a byte-pinned CSV dump of that workbook
  (`python3` + openpyxl 3.1.5, since the project venv has no openpyxl); the
  probe is otherwise unchanged analysis logic. Book window: 2,285 IS days /
  2,520 OOS days.

## 2. Question

Does ANY principled CAUSAL real-time-growth signal that risk-scales the
faithful book clear the report-only bar **G1 (OOS dSR ≥ +0.150) @ G2 (full-window
CAGR give ≤ 0.5pp)**, and survive **conservative timing** (vintage-v data
actionable only the first trading day of quarter v+1) and the **ex-2020 filter**?
Three causal signal families were tested, each both signs, both timing modes:
real-time YoY growth (`yoy`), its 4-quarter change (`accel`), and revision
momentum (latest print vs its advance print, `rev`).

## 3. Result — NO reachable seam

Champion on the same machinery: OOS SR 3.6576, full CAGR 0.2386, OOS MDD −0.0330.
Identity (θ=0) reproduces the champion exactly (all `th=0.00` cells: dSR −0.0000,
give 0.000pp), confirming the harness is faithful.

| cell | θ | OOS dSR | give | ex-2020 dSR | 2020-only dSR |
|---|---|---|---|---|---|
| OPT:accel:on | 0.25 | **−0.5142** | 1.33pp | −0.1499 | −1.6009 |
| CONS:yoy:off | 0.10 | −0.0034 | 0.50pp | +0.0188 | +0.1700 |
| CONS:accel:on | 0.10 | −0.0759 | 0.42pp | −0.0943 | −0.3213 |
| all others | 0.00 | −0.0000 | 0.00pp | 0.0000 | 0.0000 |

- The only cell with a **positive OOS dSR** is `CONS:yoy:off` at **−0.0034**
  (i.e. negative) with ex-2020 **+0.0188** — an order of magnitude below G1
  (+0.150) and its entire positive pocket is the **2020 episode** (+0.1700).
  This is the same single-2020-episode pattern that closed every macro
  conditioner (DEAD rows 79–96).
- `OPT:accel:on` (the optimistic-timing mode, which the BB3 lesson says must
  never be banked) shows the highest IS SR (4.2936) but collapses to OOS
  −0.5142 — textbook IS overfit, not a seam.
- **ROBUST (CONS & G1 & G2 & ex-2020 ≥ G1): NONE.**

## 4. Disposition

Real-time vintage revisions of US real output carry **no causal, persistent,
non-2020 information** that can clear the sealed bar against the committed
champion. The axis is **causally closed**; a sealed cycle is not warranted. The
probe and its JSON are retained as the feasibility receipt.

Consistent with the campaign's report-only convention (GPR/EPU, CFTC, EIA,
NOAA, Port-LA, NEWASSET), this closes the axis in this FINDINGS file only — no
DEAD row, no seal, no champion edit. Champion unchanged sha16
`a8ed233bd0f6fd5d`.

Probe: `work/rtm_vintage_probe.py` (CSV-backed) → `work/rtm_vintage_probe.json`.
