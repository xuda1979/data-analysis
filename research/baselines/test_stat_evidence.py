"""Regression locks for the plan §7 statistical-evidence diagnostics.

These pin the *properties* the diagnostics must satisfy (monotonicity,
boundaries, null centering) so a later refactor cannot silently invert a
selection verdict. They do NOT pin the real-panel point estimates (those live
in STAT_EVIDENCE.json and are development diagnostics, not gates).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.baselines import stat_evidence as se


def test_expected_max_sharpe_monotone_and_zero():
    assert se.expected_max_sharpe(0.001 ** 2, 1) == 0.0
    vals = [se.expected_max_sharpe(0.001 ** 2, n) for n in (2, 10, 24, 100)]
    assert vals == sorted(vals)            # non-decreasing in trial count
    assert vals[0] > 0.0


def test_dsr_single_trial_strong_is_high():
    rng = np.random.default_rng(0)
    strong = rng.normal(0.002, 0.01, 500)
    assert se.deflated_sharpe_ratio(strong, 1, 0.0)["dsr"] > 0.95


def test_dsr_is_uniform_mean_half_under_the_null():
    # Under H0 the DSR statistic is (Std)Normal, so DSR = Phi(.) is Uniform(0,1):
    # its mean over many independent noise draws must sit near 0.5 (a single
    # draw can land anywhere because its realized Sharpe can be negative).
    rng = np.random.default_rng(4)
    dsrs = [se.deflated_sharpe_ratio(rng.normal(0.0, 0.01, 500), 1, 0.0)["dsr"]
            for _ in range(400)]
    assert abs(np.mean(dsrs) - 0.5) < 0.06


def test_dsr_falls_as_trial_count_grows():
    rng = np.random.default_rng(1)
    x = rng.normal(0.001, 0.01, 1000)
    var_sr = (0.003) ** 2
    d1 = se.deflated_sharpe_ratio(x, 2, var_sr)["dsr"]
    d100 = se.deflated_sharpe_ratio(x, 100, var_sr)["dsr"]
    assert d100 <= d1                     # more trials deflates the survivor


def test_pbo_falls_toward_zero_with_a_real_edge():
    rng = np.random.default_rng(2)
    p_null, p_edge = [], []
    for _ in range(8):
        base = rng.normal(0.0, 0.01, (360, 4))
        p_null.append(se.pbo_cscv(base, n_blocks=8)["pbo"])
        edge = base.copy(); edge[:, 0] += 0.004
        p_edge.append(se.pbo_cscv(edge, n_blocks=8)["pbo"])
    assert np.mean(p_edge) < np.mean(p_null)
    assert np.mean(p_edge) < 0.15         # a clear edge is rarely overfit


def test_pbo_requires_even_blocks_and_two_configs():
    with pytest.raises(ValueError):
        se.pbo_cscv(np.zeros((100, 4)), n_blocks=5)
    with pytest.raises(ValueError):
        se.pbo_cscv(np.zeros((100, 1)), n_blocks=8)


def test_effective_sample_size_iid_and_autocorrelated():
    rng = np.random.default_rng(5)
    iid = rng.normal(0.0, 0.01, 1000)
    # ESS ~ T for iid; a single draw can stop early on one noisy positive lag,
    # so allow ordinary sampling slack rather than demanding ~exactly T.
    assert 700 < se.effective_sample_size(iid)["ess"] <= 1000
    x = np.zeros(1000)
    for t in range(1, 1000):
        x[t] = 0.5 * x[t - 1] + rng.normal(0.0, 0.01)
    ess = se.effective_sample_size(x)["ess"]
    assert ess < 450                                       # ~T/3 for AR(0.5)


def test_paired_diff_centers_on_edge_and_zero_when_identical():
    rng = np.random.default_rng(6)
    bench = rng.normal(0.0, 0.01, 800)
    port = bench + rng.normal(0.0008, 0.003, 800)          # same dates + edge
    d = se.paired_block_bootstrap_sharpe_diff(port, bench, n_boot=600)
    assert d["sharpe_diff_ann"] > 0 and d["excludes_zero"] and d["ci_low"] > 0
    self_d = se.paired_block_bootstrap_sharpe_diff(bench, bench, n_boot=300)
    assert self_d["sharpe_diff_ann"] == 0.0 and not self_d["excludes_zero"]
    a = se.paired_block_bootstrap_sharpe_diff(port, bench, n_boot=200, seed=9)
    b = se.paired_block_bootstrap_sharpe_diff(port, bench, n_boot=200, seed=9)
    assert a == b


def test_block_bootstrap_deterministic_and_excludes_zero_for_edge():
    rng = np.random.default_rng(3)
    x = rng.normal(0.002, 0.01, 800)
    a = se.block_bootstrap_sharpe_ci(x, n_boot=500, seed=7)
    b = se.block_bootstrap_sharpe_ci(x, n_boot=500, seed=7)
    assert a == b                         # seeded -> reproducible
    assert a["ci_low"] < a["sharpe_annualized"] < a["ci_high"]
    assert a["excludes_zero"] and a["ci_low"] > 0


def test_stat_evidence_artifact_matches_registry_and_gate4_verdict():
    """Drift lock for the tracked §7/§8 STAT_EVIDENCE.json (the FOLD_REPORT
    lesson: a tracked artifact with no reconciliation test can silently stale).
    Cheap checks only — no 80s frontier replay:

    - the artifact's config count and raw-trial budget match the live registry,
      so adding/removing a registered config forces a regeneration;
    - the gate-4 paired-difference verdict is honestly *negative*: A1[a-monthly]
      does NOT separate from the B4 control (95% CI contains 0). If a future
      panel/config change moves this to excludes_zero=True, that is a headline
      claim change and must be redisclosed, not slip through a silent regen.
    """
    import json
    from research.baselines.frontier import configs

    art = json.loads(
        (ROOT / "research/baselines/STAT_EVIDENCE.json").read_text())
    live = {label for label, _ in configs()}
    assert art["n_configs"] == len(live), \
        f"STAT_EVIDENCE covers {art['n_configs']} configs, registry has {len(live)}"
    assert art["raw_trials"] == 24

    paired = art["paired_diff_vs_B4"]
    # Gate-4 honest negative: the incremental best config is inconclusive vs B4.
    assert paired["excludes_zero"] is False, \
        "gate-4 verdict flipped to significant — redisclose, do not regen silently"
    assert paired["ci_low"] < 0.0 < paired["ci_high"], \
        f"95% CI [{paired['ci_low']:.3f}, {paired['ci_high']:.3f}] no longer brackets 0"
    # Both bootstrap intervals were produced; they are development diagnostics.
    assert {b["mean_block"] for b in art["bootstrap_ci_by_block"].values()} \
        == {21, 63, 126}
    # Other §7 artifacts must survive a regen: ESS disclosure, the
    # measured-CSCV-null calibration, the stale-price valuation report, and the
    # CSCV PBO itself. A silent drop of any one would erase a mandated
    # diagnostic while the surviving keys kept the artifact looking complete.
    ess = art["effective_sample_size"]
    assert {"n", "ess", "sum_rho", "k_used"} <= set(ess), \
        f"ESS disclosure lost fields: {ess}"
    assert ess["n"] == art["n_obs"], "ESS n must equal the scored obs count"
    assert 0 < ess["ess"] <= ess["n"], f"ESS {ess['ess']} outside (0, n_obs]"
    assert {"pbo", "n_splits", "mean_oos_logit"} <= set(art["pbo"]), \
        "CSCV PBO artifact lost required keys"
    assert {"mean", "sd", "real_z"} <= set(art["pbo_null"]), \
        "PBO null calibration lost required keys"
    assert "symbols" in art["stale_price_report"], "stale-price report lost symbols"


# ---------------- §7: selection-adjustment limitations disclosed -------------

def test_stale_price_report_flags_long_flat_runs_and_pins_bil_note():
    """§7 line 505: 'Mark smooth or stale prices as a valuation concern.'
    The diagnostic must count zero-return days and flag a symbol whose longest
    flat run reaches the threshold, while carrying the caller's annotation so a
    cash proxy (BIL) is disclosed as expected rather than a silent pass."""
    class _P:
        pass
    p = _P()
    # AAA: mostly moving with one long flat stretch of 4 identical closes.
    p.close = {
        "AAA": [10.0, 10.1, 10.1, 10.1, 10.1, 10.2, 10.3],
        "BIL": [100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0],
    }
    rep = se.stale_price_report(p, symbols_note={"BIL": "cash proxy"})
    aaa = rep["symbols"]["AAA"]
    assert aaa["zero_return_days"] == 3          # 10.1 repeats at idx 2,3,4
    assert aaa["longest_flat_run"] == 3
    assert aaa["flagged"] is True
    assert aaa["zero_return_fraction"] == 3 / 6
    bil = rep["symbols"]["BIL"]
    assert bil["longest_flat_run"] == 6 and bil["flagged"] is True
    assert bil["note"] == "cash proxy"
    assert set(rep["flagged_symbols"]) == {"AAA", "BIL"}


def test_stale_price_report_quiet_panel_not_flagged():
    class _P:
        pass
    p = _P()
    p.close = {"X": [1.0, 2.0, 3.0, 4.0, 5.0]}
    rep = se.stale_price_report(p)
    assert rep["symbols"]["X"]["zero_return_days"] == 0
    assert rep["symbols"]["X"]["flagged"] is False
    assert rep["flagged_symbols"] == []


def test_stat_evidence_artifact_carries_stale_report():
    """Lock that the tracked artifact actually records the valuation concern, so
    a regen that dropped it (or a silent panel change) is caught."""
    import json
    art = json.loads((ROOT / "research/baselines/STAT_EVIDENCE.json").read_text())
    assert "stale_price_report" in art, "artifact lost the §7 stale-price diagnostic"
    rep = art["stale_price_report"]
    # BIL is the expected cash proxy: flagged by flat closes but annotated.
    assert "BIL" in rep["symbols"]
    assert rep["symbols"]["BIL"]["note"], "BIL cash-proxy note was dropped"


def test_selection_limitation_disclosure_is_pinned():
    """§8 item 4 / §7: 'Report selection-adjustment limitations even if
    ordinary confidence intervals look positive.' The record must keep saying
    the diagnostics are development, not confirmation, evidence; the DSR must
    use the RAW trial count (24) with an effective-trial sensitivity band; and
    the gate-4 incremental claim must stay inconclusive. A silent regen that
    dropped any of these would let a selection-biased number read as proven."""
    import json
    art = json.loads((ROOT / "research/baselines/STAT_EVIDENCE.json").read_text())
    # raw trial count is the actual registry count, with an effective band
    assert art["dsr_raw"]["n_trials"] == 24
    assert set(art["dsr_effective"].keys()) == {"5", "10", "20", "24"}
    # gate-4 incremental claim stays honest-negative
    assert art["paired_diff_vs_B4"]["excludes_zero"] is False

    md = (ROOT / "research/baselines/STAT_EVIDENCE.md").read_text()
    flat = " ".join(md.split())   # normalize markdown line wraps
    assert "development diagnostic" in flat, \
        "record stopped labelling the figures a development diagnostic"
    assert "Not confirmation evidence" in flat, \
        "record dropped the 'not confirmation evidence' disclaimer"
    assert "selection bias" in flat, \
        "record dropped the selection-bias framing of the negative verdict"


# ---------------- §7: selector-rerun null disclosed + honest -----------------

def test_selector_null_disclosed_and_honestly_negative():
    """§7: 'Null tests must rerun the ENTIRE selector and costs; shuffling only
    a winning strategy's net returns understates search bias.' The artifact must
    rerun all registered configs on placebo panels, and the real best-in-sample
    Sharpe must be scored against that null band — with the verdict NOT claimed
    as outside the band unless |z| >= 2. The published record must disclose it,
    so a high percentile is never read as edge on its own."""
    import json
    art = json.loads((ROOT / "research/baselines/SELECTOR_NULL.json").read_text())
    from research.baselines.frontier import configs
    # the ENTIRE selector was rerun, not just the winning config
    assert art["n_configs"] == len(configs())
    assert art["reps"] >= 10
    # honest band verdict follows the stated 2-sigma rule
    z = art["real_z"]
    assert art["outside_null_band"] == (abs(z) >= 2.0), \
        "outside_null_band flag no longer matches the |z|>=2 rule"
    # on this panel the real search max is inside the null band (honest-negative)
    assert art["outside_null_band"] is False
    assert art["real_best_sharpe"] > art["null_mean"]  # real above null mean, but <2σ

    md = " ".join((ROOT / "research/baselines/STAT_EVIDENCE.md").read_text().split())
    assert "Selector-rerun null" in md, "record dropped the selector-rerun null section"
    assert "rerun the ENTIRE selector" in md
    assert "not statistically distinguishable" in md, \
        "record stopped reporting the selector null as indistinguishable"


def test_stat_evidence_md_dsr_table_matches_artifact():
    """STAT_EVIDENCE.md publishes a DSR table (trial count -> DSR / E[max
    Sharpe|null], annualized) plus the skew/kurtosis/T that feed it. Those are
    tracked published numbers; pin them to the committed STAT_EVIDENCE.json so
    a regen that moved DSR or the sample stats cannot silently stale the
    record prose."""
    import json
    import re
    art = json.loads((ROOT / "research/baselines/STAT_EVIDENCE.json").read_text())
    md = (ROOT / "research/baselines/STAT_EVIDENCE.md").read_text()

    # sample stats quoted in the formula line must equal the artifact
    assert abs(art["dsr_raw"]["skew"] - (-0.270)) < 0.001, art["dsr_raw"]["skew"]
    assert abs(art["dsr_raw"]["kurtosis_non_excess"] - 7.214) < 0.001
    assert art["dsr_raw"]["T"] == 4849
    assert f"T = {art['dsr_raw']['T']}" in md

    # each DSR-by-trial-count row in the DSR table must match dsr_effective.
    # Scope parsing to the table body that follows the "trial count N" header so
    # other tables in the doc cannot be over-matched.
    body = md.split("| trial count N", 1)[1]
    body = body.split("\n\n", 1)[0]
    table = dict(re.findall(r"\|\s*(\d+)[^|]*\|\s*\*{0,2}(0\.\d+)\*{0,2}\s*\|", body))
    assert table, "could not parse the DSR table from STAT_EVIDENCE.md"
    assert set(table) == set(art["dsr_effective"]), \
        f"DSR table rows {set(table)} != artifact {set(art['dsr_effective'])}"
    for n_str, doc_val in table.items():
        art_val = art["dsr_effective"][n_str]
        assert abs(float(doc_val) - round(art_val, 4)) < 1e-9, \
            f"DSR row N={n_str}: doc {doc_val} != artifact {round(art_val,4)}"

    # the best-in-sample survivor the DSR is computed for
    assert art["best_label"] == "A1[a-monthly]"


def test_stat_evidence_md_pbo_numbers_match_artifact():
    """STAT_EVIDENCE.md's PBO section publishes concrete CSCV numbers: PBO =
    0.7353, mean OOS logit -1.091 over 16 blocks / 20 configs / 12870 splits,
    and the null band mean 0.461 +/- 0.200 over [0.143, 0.868] with the real
    panel at +1.38 sigma. Pin the whole disclosure to STAT_EVIDENCE.json so a
    regen cannot silently move the panel's separability verdict in prose."""
    import json
    art = json.loads((ROOT / "research/baselines/STAT_EVIDENCE.json").read_text())
    md = " ".join((ROOT / "research/baselines/STAT_EVIDENCE.md").read_text().split())
    pbo, null = art["pbo"], art["pbo_null"]

    # artifact-internal shape the prose depends on
    assert pbo["n_blocks"] == 16 and pbo["n_configs"] == 20 and pbo["n_splits"] == 12870

    # the prose numbers must equal the artifact's, rounded as published
    assert f"PBO = {round(pbo['pbo'], 4)}" in md, \
        f"PBO headline drifted: doc lacks PBO = {round(pbo['pbo'],4)}"
    # the doc prints a Unicode minus (U+2212); normalize both sides before match
    norm = md.replace("\u2212", "-")
    assert f"mean OOS logit {round(pbo['mean_oos_logit'], 3)}" in norm, \
        "mean OOS logit drifted from the artifact"
    assert f"{round(null['mean'], 3):.3f}" in md, "null mean drifted"
    assert f"{round(null['sd'], 3):.3f}" in md, "null sd drifted"
    assert round(null["min"], 3) == 0.143 and round(null["max"], 3) == 0.868
    assert f"{round(null['real_z'], 2)}" in md, "real_z (sigma) drifted"
    # the honest verdict: indistinguishable from the null band
    assert null["min"] < pbo["pbo"] < null["max"], \
        "real PBO escaped the null band - verdict is no longer 'indistinguishable'"


def test_stat_evidence_md_bootstrap_and_selector_null_match_artifacts():
    """STAT_EVIDENCE.md publishes the block-bootstrap Sharpe CI table (block
    21/63/126), the paired dSharpe-vs-B4 interval, and the selector-rerun null
    band (0.237 +/- 0.223 over [-0.339, 0.397], z +1.89). Those are the
    record's central uncertainty disclosures; pin them to STAT_EVIDENCE.json
    and SELECTOR_NULL.json so a regen cannot silently move the verdicts."""
    import json
    art = json.loads((ROOT / "research/baselines/STAT_EVIDENCE.json").read_text())
    sel = json.loads((ROOT / "research/baselines/SELECTOR_NULL.json").read_text())
    md = " ".join((ROOT / "research/baselines/STAT_EVIDENCE.md").read_text().split())
    norm = md.replace("\u2212", "-")

    # block-bootstrap CI table rows: doc [lo, hi] must equal artifact
    boot = art["bootstrap_ci_by_block"]
    assert set(boot) == {"21", "63", "126"}
    for blk, v in boot.items():
        lo = f"[{v['ci_low']:.3f}".replace("-", "\u2212") if v["ci_low"] < 0 \
            else f"[{v['ci_low']:.3f}"
        doc_lo = f"[{round(v['ci_low'], 3)}"
        doc_hi = f"{round(v['ci_high'], 3)}]"
        assert doc_lo in norm and doc_hi in norm, \
            f"block {blk}: CI [{round(v['ci_low'],3)},{round(v['ci_high'],3)}] missing from doc"
        assert v["excludes_zero"] is True, f"block {blk} CI stopped excluding zero"

    # paired dSharpe-vs-B4: the honest negative must stay negative in prose
    pd = art["paired_diff_vs_B4"]
    assert pd["excludes_zero"] is False
    assert f"{round(pd['sharpe_diff_ann'], 3):+.3f}" in norm or \
           f"{round(pd['sharpe_diff_ann'], 3)}" in norm, "paired dSharpe drifted"
    assert f"[{round(pd['ci_low'], 3)}".replace("-", "\u2212") in md or \
           f"{round(pd['ci_low'], 3)}" in norm, "paired CI low drifted"
    assert "excludes zero: no" in norm

    # selector-rerun null band: real search max must stay inside -> not
    # distinguishable, which is the reinforcing negative result
    assert sel["outside_null_band"] is False
    assert round(sel["null_mean"], 3) == 0.237 and round(sel["null_sd"], 3) == 0.223
    assert round(sel["real_z"], 2) == 1.89
    assert f"{round(sel['null_mean'], 3):.3f}".replace("-", "\u2212") in norm
