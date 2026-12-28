"""Split persistent allocation and fast changes using a trailing per-asset envelope."""


def family(p, w):
    for length in (3, 5):
        smooth = w.rolling(length).mean()
        yield f"filter_mean_{length}", smooth
        for side in ("enter", "leave", "both"):
            change = w - smooth
            if side == "enter":
                # Only delay increasing a position.
                adjustment = change.clip(lower=0)
            elif side == "leave":
                adjustment = change.clip(upper=0)
            else:
                adjustment = change
            temp = w - 0.5 * adjustment
            yield (
                f"filter_{side}_{length}",
                temp.div((temp.sum(axis=1) / 0.95).clip(lower=1), axis=0),
            )
