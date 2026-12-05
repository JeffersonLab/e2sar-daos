#!/usr/bin/env python3
"""iperf3_baseline_plot.py OUT.(png|pdf) PER_RUN.csv: the paced iperf3 UDP baseline (R1), MTU 9000 left and
MTU 1500 right, each panel with its own x and y ranges.

PER_RUN.csv is the output of iperf3_paced_analyze.py (16 paced UDP streams, ebpf2203 -> ebpf2201, datagram = MTU - 28).
x: packet rate received by the receiver node (Mpps; iperf3 receiver: packets - lost over its seconds); y: packet loss rate (log) with a "0" row at the bottom for lossless runs.
Per MTU: a line through the median over the runs at each rate, and a shaded area from the lowest to the
highest run. Color = MTU (blue 9000,
orange 1500). Each series ends with a tag of its data rate at the highest packet rate. Style matches ladder_plot.py
(IEEE single column, serif 7 pt). Needs matplotlib."""
import csv, sys, statistics as st
from collections import defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator

MTU_COLORS = {9000: "#257de0", 1500: "#f47230"}
MARK = {9000: "o", 1500: "s"}
ZERO, YMIN = 1e-7, 5e-8      # where zero loss is drawn; bottom of the y axis
DATAGRAM = {m: m - 28 for m in (1500, 9000)}
MIN_FRAC = 0.9   # keep runs whose sent packet rate reached 90% of the target; x is the received rate   # iperf3 -l: UDP payload bytes per packet

runs = defaultdict(lambda: defaultdict(list))   # mtu -> nominal Mpps -> [(sent Mpps, loss, Gbps)]
for r in csv.DictReader(open(sys.argv[2])):
    if r["err"] or float(r["sent_mpps"]) < MIN_FRAC * float(r["m"]):
        continue   # failed, or the sender stalled (sent < MIN_FRAC of the target rate): not a run at that rate
    runs[int(r["mtu"])][float(r["m"])].append((float(r["recv_mpps"]), float(r["loss"]), float(r["recv_gbps"])))

plt.rcParams.update({"font.size": 7, "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
                     "font.family": "serif", "mathtext.fontset": "dejavuserif"})
XMAX = {9000: 1.28, 1500: 1.7}   # Mpps; each panel its own x range
YMAX = {9000: 0.1, 1500: 1e-6}   # each panel its own y range (MTU 1500 never lost a packet)
fig, axes = plt.subplots(1, 2, figsize=(3.5, 1.05),   # 10:3; each panel its own y axis   # left MTU 9000, right MTU 1500
                         gridspec_kw={"width_ratios": [XMAX[9000], XMAX[1500]]})   # same Mpps scale in both
for ax, mtu in zip(axes, (9000, 1500)):
    c = MTU_COLORS[mtu]
    band = []   # per rate: (x, lowest, median, highest run), zero loss on the 0 row
    for m in sorted(runs[mtu]):
        pts = runs[mtu][m]; ys = [p[1] for p in pts]
        band.append((st.median(p[0] for p in pts), max(min(ys), ZERO), max(st.median(ys), ZERO), max(max(ys), ZERO)))
    xs = [b[0] for b in band]
    ax.fill_between(xs, [b[1] for b in band], [b[3] for b in band], color=c, alpha=0.25, linewidth=0,
                    zorder=2)   # area: lowest to highest run
    ax.plot(xs, [b[2] for b in band], color=c, linewidth=1.0, marker=MARK[mtu], markersize=3.2,
            markerfacecolor=c, markeredgecolor="white", markeredgewidth=0.4, zorder=3)   # median line
    top = max(runs[mtu])   # tag the data rate at the highest packet rate
    pts = runs[mtu][top]
    x = st.median(p[0] for p in pts); g = st.median(p[2] for p in pts); y = max(st.median(p[1] for p in pts), ZERO)
    ax.annotate(f"{g:.0f} Gbps", (x, y), xytext=(0, 6), textcoords="offset points", ha="right", va="bottom",
                fontsize=6, color=c)
    ax.set_title(f"MTU {mtu}", fontsize=6, color=c, fontweight="bold",
                 loc="left", pad=3)
    ax.set_yscale("log"); ax.set_ylim(YMIN, YMAX[mtu])
    ticks = [ZERO] + [10.0 ** k for k in range(-6, 0) if 10.0 ** k <= YMAX[mtu]]
    ax.set_yticks(ticks)
    ax.set_yticklabels(["0"] + [f"$10^{{{k}}}$" if k % 2 == 0 else "" for k in range(-6, 0)   # every other decade
                                if 10.0 ** k <= YMAX[mtu]])
    ax.axhspan(YMIN, 3e-7, color="#f0f0f0", zorder=0)   # the 0 row
    ax.set_xlim(0, XMAX[mtu]); ax.xaxis.set_major_locator(MultipleLocator(0.4))
    ax.tick_params(length=2.5, pad=2)
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.5); ax.set_axisbelow(True)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
axes[0].set_ylabel("Loss rate", labelpad=2)
fig.supxlabel("Packet rate per receiver node (Mpps)", fontsize=7, y=0.01)
fig.tight_layout(pad=0.3, w_pad=0.8)
fig.savefig(sys.argv[1], dpi=300)
print("wrote", sys.argv[1])
