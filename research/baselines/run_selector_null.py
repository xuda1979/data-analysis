"""Emit the plan §7 selector-rerun null distribution artifact.

Reruns the FULL registered selector (frontier.configs()) on a set of placebo
panels (see selector_null.py) and records the best-in-sample Sharpe the search
finds under the null, alongside the real best-in-sample Sharpe read against that
band. Writes research/baselines/SELECTOR_NULL.json.

The full selector over 20 configs is ~37s per panel. A default of 10 placebo
reps (~6 min) is a bounded, honest first pass; raise --reps for a tighter band.

Run: .venv/bin/python research/baselines/run_selector_null.py [--reps N]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.baselines.frontier import END, configs
from research.baselines.panel import load_panel
from research.baselines.selector_null import null_distribution

OUT = ROOT / "research/baselines/SELECTOR_NULL.json"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=10)
    ap.add_argument("--seed", type=int, default=20261106)
    ap.add_argument("--mean-block", type=int, default=21)
    args = ap.parse_args()

    panel = load_panel(end=END)
    cfgs = configs()
    res = null_distribution(panel, cfgs, args.reps, seed=args.seed,
                            mean_block=args.mean_block)
    out = {"end": END, "n_configs": len(cfgs), **res}
    OUT.write_text(json.dumps(out, indent=1, sort_keys=True))

    print(f"selector-rerun null: {res['reps']} placebo panels x {len(cfgs)} "
          f"configs (block mean {res['mean_block']})")
    print(f"  real best-in-sample: {res['real_best_label']} "
          f"Sharpe {res['real_best_sharpe']:.3f}")
    print(f"  null best-in-sample: {res['null_mean']:.3f} +/- {res['null_sd']:.3f} "
          f"[{res['null_min']:.3f}, {res['null_max']:.3f}]")
    print(f"  real percentile {res['real_percentile']*100:.0f}%, "
          f"z = {res['real_z']:+.2f}; outside null band: {res['outside_null_band']}")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
