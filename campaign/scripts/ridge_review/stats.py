"""Reuse the registered estimator with Memory as the second comparison."""

from ..ridge_rotation import intervals


def estimates(net, rates, name, block):
    if list(net)[:2] != ["reference", "memory"] or "guard" in net:
        raise ValueError("Unexpected control names")
    report = intervals.estimates(net.rename(columns={"memory": "guard"}), rates, name, block)
    report["memory"] = report.pop("guard")
    key = "simultaneous_sharpe_gain_vs_guard"
    if key in report:
        report["simultaneous_sharpe_gain_vs_memory"] = report.pop(key)
    return report
