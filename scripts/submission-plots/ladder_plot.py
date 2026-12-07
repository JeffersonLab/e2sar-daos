#!/usr/bin/env python3
"""ladder_plot.py OUT.(png|pdf) IPERF_PER_RUN.csv|- [LADDER_RESULTS.csv ...]: receiver-capacity ladder figure
(- leaves the iperf3 series out; iperf3_baseline_plot.py draws it on its own).

Two panels stacked, MTU 9000 on top and MTU 1500 below; marker shape = series (iperf3 circle,
reassemble-only square, + DAOS triangle, via LB diamond), color = MTU (blue 9000, orange 1500).
X_GBPS picks the shared bottom x axis: data rate (Gbps) with each panel's top axis in Mpps, or the other way round (Gbps =
Mpps x payload per packet PAYLOAD[mtu] x 8); y: loss rate (log). Per rate: a marker at the median over all runs,
and a vertical bar from the lowest to the highest run (no connecting lines). SHOW_ZERO picks how zero
loss is drawn. False (default): a rate with no loss in any run is not drawn, a bar running to the bottom axis
means at least one run at that rate was lossless, and a bar without a marker means the median run was lossless.
True: zero loss goes on a shaded "0" row at the bottom. Series:
  iperf3 (paced UDP, 16 streams; per_run.csv of iperf3_paced_analyze.py): packet loss rate;
  each ladder step (results.csv of ladder_recv.sh: dryrun, daos, lb): event loss rate, its
  packet rate = rate_gbps * 1e9 / 8 / (MTU - 28 - E2SAR headers) per node. With a send_errors column
  (ladder_send_errors.sh), packets the sender failed to send are taken out: each one loses one event that
  never left the sender, so loss = (lost - send_errors) / (sent - send_errors).
Dashed verticals mark the per-node packet rates of the paper's Sec. IV-C runs (constants below).
Needs matplotlib."""
import csv, sys, statistics as st
from collections import defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

MARKERS = {"iperf3": "o", "dryrun": "s", "daos": "^", "lb": "D"}
MSIZE = {"o": 4.5, "s": 4.2, "^": 5.0, "D": 3.9}   # similar visual area
MTU_COLORS = {9000: "#257de0", 1500: "#f47230"}
SECOND = "#808080"   # gray for the top (second-unit) axis: tick numbers, ticks and title
FRAMES = {9000: "1 MiB synthetic frames", 1500: "171 KiB simulated frames"}   # under each panel's MTU tag
X_GBPS = False   # True: shared bottom x axis in Gbps, each panel's top axis in Mpps; False: the other way round
U = 0.9 if X_GBPS else 0.012   # x units for dodge, bar caps and tag offsets
DODGE = {"iperf3": 0.0, "dryrun": -1.0, "daos": 0.0, "lb": 1.0}   # in U; E2SAR steps side by side at a rate
NAMES = {"iperf3": "iperf3 (packet loss)", "dryrun": "Reassemble only",
         "daos": "Reassemble + DAOS write", "lb": "Reassemble + DAOS write via LB"}
# Sec. IV-C per-node packet rates: (MTU, Mpps, label)
# side = which way the tag opens from its line ("right" = text ends at the line, on its left)
PAPER = [(1500, 0.91, "E2E", "left"),
         (9000, 0.56, "$C_{near}\\rightarrow B\\rightarrow A$", "left"),
         (9000, 0.36, "$C_{far}\\rightarrow B\\rightarrow A$", "right")]
SHOW_ZERO = True   # True: draw zero loss on a "0" row at the bottom of the y axis
ZERO = 1e-7   # where zero loss is drawn with SHOW_ZERO
YMIN = 5e-8 if SHOW_ZERO else 3e-7   # bottom of the y axis
PAYLOAD = {m: m - 64 for m in (1500, 3000, 4500, 6000, 7500, 9000)}   # IPv4 20 + UDP 8 + LB 16 + RE 20 B (e2sarHeaders.hpp)

series = defaultdict(list)   # (name, mtu) -> [(mpps, loss)]
for r in (csv.DictReader(open(sys.argv[2])) if sys.argv[2] != "-" else []):   # "-": no iperf3 series
    if r["err"]:
        continue
    series[("iperf3", int(r["mtu"]))].append((float(r["sent_mpps"]), float(r["loss"])))
for f in sys.argv[3:]:
    for r in csv.DictReader(open(f)):
        mtu = int(r["mtu"])
        size = int(r["size"])   # event bytes; packets per event = ceil(size / payload), the last one short
        mpps = float(r["rate_gbps"]) * 1e9 / 8 / size * -(-size // PAYLOAD[mtu]) / 1e6
        se = int(r.get("send_errors") or 0)   # sender-side failures, not receiver loss
        sent, lost = int(r["sent"]), int(r["lost"])
        loss = max(lost - se, 0) / (sent - se) if se else float(r["loss_rate"])
        series[(r["step"], mtu)].append((mpps, loss))

from matplotlib.lines import Line2D
plt.rcParams.update({"font.size": 7, "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
                     "font.family": "serif", "mathtext.fontset": "dejavuserif"})
XLAB = {True: "Data rate per receiver node (Gbps)", False: "Packet rate per receiver node (Mpps)"}
def XC(mpps, mtu):   # plot x coordinate of a packet rate
    return mpps * PAYLOAD[mtu] * 8 / 1e3 if X_GBPS else mpps
fig, axes = plt.subplots(2, 1, figsize=(3.5, 3.7), sharex=True)   # IEEE single column; one Mpps axis
TICKS = [1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1, 1]
LABELS = ["$10^{-6}$", "$10^{-5}$", "$10^{-4}$", "$10^{-3}$", "$10^{-2}$", "$10^{-1}$", "1"]
if SHOW_ZERO:
    TICKS = [ZERO] + TICKS; LABELS = ["0"] + LABELS
for ax, mtu in zip(axes, (9000, 1500)):
    c = MTU_COLORS[mtu]
    for name in ("iperf3", "dryrun", "daos", "lb"):
        pts = series.get((name, mtu))
        if not pts:
            continue
        mk = MARKERS[name]
        by = defaultdict(list)
        for x, y in pts:
            by[round(x, 2)].append(y)
        med = []
        for x0 in sorted(by):
            ys = by[x0]; x = XC(x0, mtu) + DODGE[name] * U
            if SHOW_ZERO:
                lo, hi = max(min(ys), ZERO), max(max(ys), ZERO)   # zero loss goes on the 0 row
            else:
                if max(ys) == 0:
                    continue                      # no loss in any run at this rate: nothing to draw
                lo, hi = (min(ys) if min(ys) > 0 else YMIN), max(ys)   # a lossless run: bar to the bottom axis
            if hi > lo:
                ax.vlines(x, lo, hi, color=c, linewidth=0.8, alpha=0.7, zorder=2)
                for yy in (lo, hi):
                    if yy > YMIN:
                        ax.hlines(yy, x - 0.7 * U, x + 0.7 * U, color=c, linewidth=0.8, alpha=0.7, zorder=2)
            m = st.median(ys)
            if SHOW_ZERO or m > 0:
                med.append((x, max(m, ZERO) if SHOW_ZERO else m))
        if med:
            ax.plot([x for x, _ in med], [y for _, y in med], linestyle="none",
                    marker=mk, markersize=MSIZE[mk], markerfacecolor=c, markeredgecolor="white",
                    markeredgewidth=0.5, zorder=3)
    for m, x, lab, side in PAPER:
        if m != mtu:
            continue
        x = XC(x, m)
        ax.axvline(x, color="#6b6b6b", linestyle=":" if m == 1500 else "-.", linewidth=0.7, zorder=1)
        ax.text(x + {"left": U, "right": -U, "center": 0}[side], 0.6, lab, fontsize=6, color="#3a3a3a",
                ha=side, va="top")   # inside the axes, at the top
    ax.text(0.99, 0.97, f"MTU {mtu}", transform=ax.transAxes, ha="right", va="top", fontsize=7, color=c,
            fontweight="bold")
    ax.text(0.99, 0.86, FRAMES[mtu], transform=ax.transAxes, ha="right", va="top", fontsize=6, color=c)
    ax.set_yscale("log"); ax.set_ylim(YMIN, 1)
    if SHOW_ZERO:
        ax.axhspan(YMIN, 3e-7, color="#f0f0f0", zorder=0)   # the 0 row
    ax.set_yticks(TICKS); ax.set_yticklabels(LABELS)
    ax.tick_params(length=2.5, pad=2)
    ax.set_ylabel("Loss rate", labelpad=2)
    if ax is axes[-1]:
        ax.set_xlabel(XLAB[X_GBPS], labelpad=2)
    k = PAYLOAD[mtu] * 8 / 1e3   # Mpps -> Gbps
    f, g = (lambda v, k=k: v / k), (lambda v, k=k: v * k)   # Gbps -> Mpps, Mpps -> Gbps
    top = ax.secondary_xaxis("top", functions=(f, g) if X_GBPS else (g, f))
    top.set_xlabel(XLAB[not X_GBPS], labelpad=2, color=SECOND)
    top.tick_params(length=2.5, pad=1, colors=SECOND)   # the second unit stays in the background
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.5); ax.set_axisbelow(True)
    # right border kept (box on the right as well)
axes[0].set_xlim(0, max(XC(x, m) for (n, m), pts in series.items() for x, _ in pts) * 1.04)   # shared
present = [n for n in ("iperf3", "dryrun", "daos", "lb")
           if any((SHOW_ZERO and (n, m) in series) or any(p[1] > 0 for p in series.get((n, m), []))
                  for m in (1500, 9000))]
h = [Line2D([], [], color="#555555", linestyle="none", marker=MARKERS[n], markersize=MSIZE[MARKERS[n]])
     for n in present]
l = [NAMES[n] for n in present]
h, l = h[0::2] + h[1::2], l[0::2] + l[1::2]   # two columns filled top to bottom: read across in series order
fig.legend(h, l, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=2, fontsize=6, frameon=False,
           handlelength=1.0, borderpad=0.2, labelspacing=0.25, columnspacing=1.0, handletextpad=0.4)   # outside, on top
# caption: marker = median, bar = min-max over runs; how zero loss is shown depends on SHOW_ZERO
fig.tight_layout(pad=0.3, rect=(0, 0, 1, 0.93), h_pad=0.8)   # room for the legend above
fig.savefig(sys.argv[1], dpi=300)
print("wrote", sys.argv[1])
