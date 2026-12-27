"""Keep the existing paired estimator and report the actual comparator by name."""

from ..ridge_rotation import intervals


def compare(net, rates, name, block=21):
    if list(net.columns[:2]) != ["reference", "rotation"] or "guard" in net:
        raise ValueError("Expected the matched reference and Rotation first")
    # The frozen estimator has a fixed internal name for column two.
    result = intervals.estimates(net.rename(columns={"rotation": "guard"}), rates, name, block)
    result["rotation"] = result.pop("guard")
    if "family_size" in result:
        result["simultaneous_sharpe_gain_vs_rotation"] = result.pop(
            "simultaneous_sharpe_gain_vs_guard"
        )
    return result
