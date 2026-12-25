"""Plot the worst daily drawdown in each month of a drawdown study."""
import sys
from pathlib import Path

import matplotlib as mpl
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import PercentFormatter


def chart(folder):
    data = pd.read_csv(folder / "daily.csv", parse_dates=["date"], index_col="date")
    names = {"corrected": ("Corrected comparison", "#a53e23"),
             "proxy": ("Gas spot simulation", "#1557a0"),
             "defensive": ("Lower-risk spot simulation", "#057465"),
             "etf": ("ETF prices only", "#69449d")}
    mpl.rcParams.update({"svg.fonttype": "none", "svg.hashsalt": "iter61", "font.size": 10,
                         "text.color": "#132d41", "axes.spines.top": False,
                         "axes.spines.left": False, "axes.spines.bottom": False,
                         "axes.spines.right": False, "axes.titleweight": "bold"})
    fig, axes = plt.subplots(4, 1, sharex=True, figsize=(11.5, 7.5))
    fig.subplots_adjust(top=.83, bottom=.105, left=.075, right=.965, hspace=.62)
    fig.text(.018, .939, "How far did each portfolio fall from its previous high?",
             weight="bold", size=17)
    fig.text(.018, .89, "Worst daily drawdown in each month   /   March 2008 – August 2026"
             "   /   Spot simulations assume transferable gas quotes", size=10.5)
    for ax, (col, (label, color)) in zip(axes, names.items()):
        nav = (1 + data[col]).cumprod()
        dd = nav/nav.cummax().clip(lower=1) - 1
        trough = dd.idxmin()
        monthly = dd.groupby(dd.index.to_period("M")).min()
        dates = monthly.index.to_timestamp()
        ax.fill_between(dates, monthly.values, 0, color=color, alpha=.22)
        ax.plot(dates, monthly.values, color=color, lw=1.25)
        ax.scatter(trough.replace(day=1), dd.min(), color=color, s=20, zorder=3)
        ax.set_title(label, loc="left", size=11, color=color)
        ax.set_title(f"{dd.min():.2%}   /   {trough:%d %b %Y}", loc="right", size=10)
        ax.set_ylim(-.30, .01)
        ax.set_yticks([0, -.1, -.2, -.3])
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.tick_params(axis="both", length=0, colors="#40566b", labelsize=9)
        ax.grid(color="#d7e1e8", lw=.6)
        ax.set_axisbelow(True)
        ax.set_xlim(pd.Timestamp("2008-01-01"), pd.Timestamp("2026-10-01"))
    axes[-1].xaxis.set_major_locator(mdates.YearLocator(2))
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    fig.text(.018, .025, "Daily peaks include opening capital. Dates above each panel identify"
             " the trough. All variants were selected on historical data.", size=9.5)
    path = folder / "drawdown.svg"
    fig.savefig(path, metadata={"Date": None})
    content = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(line.rstrip() for line in content) + "\n", encoding="utf-8")
    plt.close(fig)


if __name__ == "__main__":
    chart(Path(sys.argv[1]))
