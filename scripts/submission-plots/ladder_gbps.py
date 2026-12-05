#!/usr/bin/env python3
"""ladder_gbps.py OUT.(png|pdf) LADDER_RESULTS.csv ...: the throughput the receiver took in, per ladder step (R2-R4).

Companion of ladder_bars.py (same layout and colors), with the receiver's ingest rate instead of the loss rate.
Two panels, MTU 9000 (1 MiB synthetic frames) on top and MTU 1500 (171 KiB simulated frames) below. x: the rates
set in the grid, one group each; in a group one bar per step (results.csv of ladder_recv.sh: dryrun, daos, lb),
light (reassemble only) to dark (via LB). Bar height: median of ingest_gbps over the runs (bytes reassembled, or
committed to DAOS, over the receive window, measured on the receiver); whisker: lowest to highest run. A short
black line across each group marks the rate set. Needs matplotlib."""
import csv, sys, statistics as st
from collections import defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

STEPS = ("dryrun", "daos", "lb")
SHORT = {"dryrun": "Reassemble only", "daos": "+ DAOS write", "lb": "+ DAOS write via LB"}
SHADES = {9000: ("#a9cdf5", "#5a9ee8", "#1a5fb0"), 1500: ("#f9c4a3", "#f4894f", "#b8501a")}
FRAMES = {9000: "1 MiB synthetic frames", 1500: "171 KiB simulated frames"}
TITLE_COLOR = {9000: "#257de0", 1500: "#f47230"}
LEGEND = ("#cfcfcf", "#8f8f8f", "#3f3f3f")

gbps = defaultdict(list)   # (mtu, step, rate) -> [ingest Gbps]
for f in sys.argv[2:]:
    for r in csv.DictReader(open(f)):
        if r.get("ingest_gbps"):
            gbps[(int(r["mtu"]), r["step"], float(r["rate_gbps"]))].append(float(r["ingest_gbps"]))

plt.rcParams.update({"font.size": 7, "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
                     "font.family": "serif", "mathtext.fontset": "dejavuserif"})
fig, axes = plt.subplots(2, 1, figsize=(3.5, 2.1))   # 5:3, as ladder_bars.py
W = 0.26
for ax, mtu in zip(axes, (9000, 1500)):
    rates = sorted({k[2] for k in gbps if k[0] == mtu})
    steps = [s for s in STEPS if any((mtu, s, r) in gbps for r in rates)]
    for j, s in enumerate(steps):
        c = SHADES[mtu][STEPS.index(s)]
        for i, rate in enumerate(rates):
            ys = gbps.get((mtu, s, rate))
            if not ys:
                continue
            x = i + (j - (len(steps) - 1) / 2) * W
            ax.bar(x, st.median(ys), width=W * 0.92, color=c, edgecolor="none", zorder=2)
            if max(ys) > min(ys):
                ax.vlines(x, min(ys), max(ys), color="#333333", linewidth=0.6, zorder=3)
    for i, rate in enumerate(rates):   # the rate set
        ax.hlines(rate, i - 1.5 * W, i + 1.5 * W, color="black", linewidth=0.7, linestyle="--", zorder=4)
    ax.set_xticks(range(len(rates))); ax.set_xticklabels([f"{r:g}" for r in rates])
    ax.annotate("Target Gbps", (1.0, 0), xycoords="axes fraction", xytext=(3, -1.5), textcoords="offset points",
                ha="left", va="top", fontsize=6)
    ax.text(0.0, 1.03, f"MTU {mtu}, {FRAMES[mtu]}", transform=ax.transAxes, ha="left", va="bottom", fontsize=6.5,
            color=TITLE_COLOR[mtu], fontweight="bold")
    ax.set_xlim(-0.55, len(rates) - 0.45); ax.set_ylim(0, max(rates) * 1.12)
    ax.tick_params(length=2.5, pad=2); ax.tick_params(axis="x", length=0, pad=1.5)
    ax.set_ylabel("Ingest (Gbps)", labelpad=2)
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.5); ax.set_axisbelow(True)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
h = [Patch(facecolor=LEGEND[i], label=SHORT[s]) for i, s in enumerate(STEPS) if any(k[1] == s for k in gbps)]
h.append(Line2D([], [], color="black", linewidth=0.7, linestyle="--", label="Target rate"))
fig.legend(handles=h, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=4, fontsize=6, frameon=False,
           handlelength=1.2, borderpad=0.2, labelspacing=0.25, columnspacing=0.8, handletextpad=0.4)
fig.tight_layout(pad=0.3, rect=(0, 0, 0.94, 0.94), h_pad=0.6)
fig.savefig(sys.argv[1], dpi=300)
print("wrote", sys.argv[1])
