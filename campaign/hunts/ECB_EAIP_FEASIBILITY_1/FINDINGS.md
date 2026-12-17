# ECB_EAIP_FEASIBILITY_1 — report-only reachability bound on the Euro-area industrial-production axis

**Status: `REPORT_ONLY_NOT_A_HUNT` — axis CLOSED. No seal, no `FINDINGS_PRECOMMIT.md`,
no candidate weight vector, no gate statistic on a tradeable rule, no DEAD row, no
champion change.** Closes the last unprobed ECB-portal candidate from DISCOVERY §9.3
(EA IMF/activity). Like RTMACRO/GPR/EPU/CFTC/EIA/NOAA/Port-LA, a cheap report-only
probe confirms or refutes reachability before any sealed cycle.

## 1. Data (acquired, write-once)

- `work/ea_ip.csv` (sha256 `f84fef37…c92a69ae`) — ECB Data Portal
  `STS/M.I8.W.PROD.NS0010.4.000`: Euro-area-19 (fixed composition) monthly
  Industrial Production Index, total industry NACE Rev2, working-day adjusted,
  2021=100. 296 monthly rows 2000-01..**2024-08**. Keyless direct egress
  (`curl --noproxy '*'`, HTTP 200).
- **Span limitation disclosed:** the series ends 2024-08, i.e. **541 of the 2,520
  OOS book days (21.5%) lie after the last print** and are ffill-carried. This is
  a real-time feed that Eurostat stopped updating at the old EA-19 composition;
  the axis is *also* stale, not only weak. A fresher successor series would be a
  different (re-opened) axis.

## 2. Cheap echo test (data-only, before the book probe)

- EA IP vs US IPMAN (`fredgraph.csv?id=IPMAN`, runs to 2026-10): level corr
  0.362, MoM-change corr **0.141** — weakly coupled real-activity series, not a
  pure echo, so the book probe is warranted.
- EA IP YoY vs champion monthly return: **−0.1705**; US IPMAN YoY vs champion:
  **−0.181**. EA IP is *no stronger* than the US real-activity series, which sits
  in the already-closed macro-activity family (DEAD rows 79–96).

## 3. Faithful-book causal screen

Champion on the same machinery: OOS SR 3.6576, full CAGR 0.2386, OOS MDD −0.0330
(G1 bar +0.150). Identity (θ=0) reproduces the champion exactly (all `th=0.00`
cells: dSR −0.0000, give 0.000pp). Two causal signals (EA-IP YoY, EA-IP 3m
momentum), both signs, both timing modes; θ IS-selected under G2 (≤0.5pp give) and
IS-MDD slack.

| cell | θ | OOS dSR | give | ex-2020 dSR | 2020-only dSR |
|---|---|---|---|---|---|
| OPT:mom3:on | 0.15 | **+0.0588** | **1.045pp** | −0.0072 | +0.0672 |
| OPT:yoy:on | 0.10 | −0.0054 | 0.27pp | +0.0020 | −0.3521 |
| CONS:yoy:on | 0.05 | +0.0002 | −0.04pp | +0.0050 | −0.0876 |
| CONS:mom3:off | 0.20 | −0.2182 | −1.04pp | −0.1407 | −0.3079 |
| all other cells | 0.00 | −0.0000 | 0.00pp | 0.0000 | 0.0000 |

- The best OOS dSR (+0.0588) is **~40% of G1** and is bought with **1.045pp of
  CAGR give, double the 0.5pp G2 budget** → G2-infeasible. Its ex-2020 edge is
  **−0.0072** (slightly negative): the apparent OOS gain is nearly all the
  residual 2020 pocket plus a freshness artifact, not persistent information.
- Every deliverable-θ cell that satisfies G2 has OOS dSR ≤ +0.0002.
- **ROBUST (CONS & G1 & G2 & ex-2020 ≥ G1): NONE.**

## 4. Disposition

Euro-area industrial production carries **no causal, persistent, non-2020
information** that can clear the sealed bar against the committed champion, and
the available series is additionally stale (ends 2024-08). The axis is
**causally closed**; a sealed cycle is not warranted.

This amends DISCOVERY §9.3: the ECB portal is live, but its EA *activity* axis —
like its EA *curve* axis (§9.4) — is a weaker echo of an already-closed US stream
and adds nothing orthogonal. CBOE options (forward-only) remains the sole open
lawful new-data axis. Champion unchanged sha16 `a8ed233bd0f6fd5d`.

Probe: `work/eaip_probe.py` → `work/eaip_probe.json`.
