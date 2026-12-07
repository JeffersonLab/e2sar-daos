#!/usr/bin/env python3
"""ladder_bars.py OUT.(png|pdf) LADDER_RESULTS.csv ...: the receiver-capacity ladder (R2-R4) as grouped bars.

Two panels, MTU 9000 (1 MiB synthetic frames) on top and MTU 1500 (171 KiB simulated frames) below. x: the rates
set in the grid, one group each, labeled with the data rate set (Gbps) and below it the packet rate the receiver
node took in (Mpps, gray: median ingest_gbps of all runs at that rate x packets per frame / frame bytes). In a group, one bar per step (results.csv of ladder_recv.sh: dryrun, daos, lb), in shades of
the MTU color from light (reassemble only) to dark (via LB). Bar height: median event loss rate over the runs (log);
whisker: lowest to highest run. A median of zero draws no bar but a "0" at the bottom of its slot; a whisker to
the bottom axis means a lossless run. Packets the sender failed to send (send_errors column, from
ladder_send_errors.sh) are taken out of the loss. Dotted lines mark the per-node rates of the Sec. IV-C runs,
placed between the groups by their data rate. Style matches ladder_plot.py. Needs matplotlib."""
import csv, sys, statistics as st
from collections import defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

STEPS = ("dryrun", "daos", "lb")
SHORT = {"dryrun": "Reassemble only", "daos": "+ DAOS write", "lb": "+ DAOS write via LB"}   # legend
NAMES = {"dryrun": "Reassemble only", "daos": "Reassemble + DAOS write", "lb": "Reassemble + DAOS write via LB"}
SHADES = {9000: ("#a9cdf5", "#5a9ee8", "#1a5fb0"), 1500: ("#f9c4a3", "#f4894f", "#b8501a")}   # light -> dark
FRAMES = {9000: "1 MiB synthetic frames", 1500: "171 KiB simulated frames"}
TITLE_COLOR = {9000: "#257de0", 1500: "#f47230"}
PAYLOAD = {m: m - 64 for m in (1500, 9000)}   # IPv4 20 + UDP 8 + LB 16 + RE 20 B
PAPER = [(1500, 10.5, "E2E"), (9000, 40.0, "$C_{near}\\rightarrow B\\rightarrow A$"),
         (9000, 26.0, "$C_{far}\\rightarrow B\\rightarrow A$")]   # (MTU, Gbps per node, label)
YMIN = 3e-7
SECOND = "#808080"

loss = defaultdict(list)   # (mtu, step, rate) -> [loss]
size = {}
ingest = defaultdict(list)   # (mtu, rate set) -> receiver ingest Gbps of every run, all steps
for f in sys.argv[2:]:
    for r in csv.DictReader(open(f)):
        mtu, rate = int(r["mtu"]), float(r["rate_gbps"])
        se = int(r.get("send_errors") or 0)
        sent, lost = int(r["sent"]), int(r["lost"])
        loss[(mtu, r["step"], rate)].append(max(lost - se, 0) / (sent - se) if sent > se else 0.0)
        size[mtu] = int(r["size"])
        if r.get("ingest_gbps"):
            ingest[(mtu, rate)].append(float(r["ingest_gbps"]))   # measured on the receiver

plt.rcParams.update({"font.size": 7, "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
                     "font.family": "serif",   # Times, as the paper's other figures
                     "font.serif": ["Times New Roman", "Times", "Nimbus Roman", "STIXGeneral"],
                     "mathtext.fontset": "stix", "pdf.fonttype": 42, "ps.fonttype": 42,
                     "hatch.color": "white", "hatch.linewidth": 0.5})
HATCH = {"dryrun": "", "daos": "////", "lb": "xxxx"}   # tells the steps apart in grayscale too
YTOP = {9000: 1.0, 1500: 0.1}     # headroom above the data for the path labels
LABEL_Y = {9000: 0.45, 1500: 0.05}
fig, axes = plt.subplots(2, 1, figsize=(3.5, 2.0), gridspec_kw={"height_ratios": (2, 1)})   # MTU 1500 panel: mostly zeros, half height
W = 0.26
for ax, mtu in zip(axes, (9000, 1500)):
    rates = sorted({k[2] for k in loss if k[0] == mtu})
    steps = [s for s in STEPS if any((mtu, s, r) in loss for r in rates)]
    for j, s in enumerate(steps):
        c = SHADES[mtu][STEPS.index(s)]
        for i, rate in enumerate(rates):
            ys = loss.get((mtu, s, rate))
            if not ys:
                continue
            x = i + (j - (len(steps) - 1) / 2) * W
            m = st.median(ys)
            if m > 0:
                ax.bar(x, m - YMIN, bottom=YMIN, width=W * 0.92, color=c, edgecolor="none", hatch=HATCH[s], zorder=2)
            else:
                ax.text(x, YMIN * 1.3, "0", ha="center", va="bottom", fontsize=5, color=c, zorder=3)
            if max(ys) > 0 and max(ys) > min(ys):
                lo = min(ys) if min(ys) > 0 else YMIN
                ax.vlines(x, lo, max(ys), color="#333333", linewidth=0.6, zorder=3)
                ax.hlines(max(ys), x - W * 0.25, x + W * 0.25, color="#333333", linewidth=0.6, zorder=3)
                if lo > YMIN:
                    ax.hlines(lo, x - W * 0.25, x + W * 0.25, color="#333333", linewidth=0.6, zorder=3)
    pkts = -(-size[mtu] // PAYLOAD[mtu])
    ax.set_xticks(range(len(rates)))
    ax.set_xticklabels([f"{r:g}" for r in rates])
    for i, r in enumerate(rates):   # the packet rate under each data rate, gray
        g = st.median(ingest[(mtu, r)]) if ingest.get((mtu, r)) else r   # receiver-measured, else the rate set
        mpps = g * 1e9 / 8 / size[mtu] * pkts / 1e6
        ax.annotate(f"{mpps:.2f}", (i, 0), xycoords=("data", "axes fraction"), xytext=(0, -10),
                    textcoords="offset points", ha="center", va="top", fontsize=6, color=SECOND)
    ax.annotate("Gbps", (1.0, 0), xycoords="axes fraction", xytext=(3, -1.5), textcoords="offset points",
                ha="left", va="top", fontsize=6)
    ax.annotate("Mpps", (1.0, 0), xycoords="axes fraction", xytext=(3, -10), textcoords="offset points",
                ha="left", va="top", fontsize=6, color=SECOND)
    for m, g, lab in PAPER:
        if m != mtu:
            continue
        k = max(i for i, r in enumerate(rates) if r <= g) if g >= rates[0] else 0
        x = k + (g - rates[k]) / (rates[k + 1] - rates[k]) if k + 1 < len(rates) else k
        ax.axvline(x, color="#6b6b6b", linestyle=":", linewidth=0.7, zorder=1)
        side = "right" if lab.startswith("$C_{far}") else "left"   # C_far opens to the left of its line
        ax.text(x + (-0.06 if side == "right" else 0.06), LABEL_Y[mtu], lab, fontsize=6, color="#3a3a3a", ha=side,
                va="top")   # inside, at the top
    ax.text(0.0, 1.03, f"MTU {mtu}, {FRAMES[mtu]}", transform=ax.transAxes, ha="left", va="bottom", fontsize=6.5,
            color=TITLE_COLOR[mtu])   # panel title
    ax.set_yscale("log"); ax.set_ylim(YMIN, YTOP[mtu])
    ticks = [1e-6, 1e-4, 1e-2, 1.0] if mtu == 9000 else [1e-6, 1e-4, 1e-2]
    ax.set_yticks(ticks); ax.minorticks_off()
    ax.set_yticklabels(["$10^{%d}$" % round(__import__("math").log10(t)) if t < 1 else "1" for t in ticks])
    ax.set_xlim(-0.55, len(rates) - 0.45)
    ax.tick_params(length=2.5, pad=2); ax.tick_params(axis="x", length=0, pad=1.5)
    ax.set_ylabel("Event loss rate", labelpad=2)
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.5); ax.set_axisbelow(True)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
LEGEND = ("#cfcfcf", "#8f8f8f", "#3f3f3f")   # neutral shades: the panels carry the MTU color
h = [Patch(facecolor=LEGEND[i], hatch=HATCH[s], edgecolor="none", label=SHORT[s]) for i, s in enumerate(STEPS)
     if any(k[1] == s for k in loss)]
fig.legend(handles=h, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=3, fontsize=6, frameon=False,   # one row on top of the figure
           handlelength=1.2, borderpad=0.2, labelspacing=0.25, columnspacing=1.0, handletextpad=0.4)
fig.tight_layout(pad=0.3, rect=(0, 0, 0.97, 0.94), h_pad=0.6)
fig.savefig(sys.argv[1], dpi=300)
print("wrote", sys.argv[1])
