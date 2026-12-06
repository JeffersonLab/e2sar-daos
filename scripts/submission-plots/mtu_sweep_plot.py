#!/usr/bin/env python3
"""mtu_sweep_plot.py OUT.(png|pdf) SWEEP_DIR: the R4 MTU sweep (E2SAR + DAOS write via the LB, ebpf2203 -> ebpf2201).

SWEEP_DIR holds pps_1MiB.csv, pps_171KiB.csv, gbps_1MiB.csv, gbps_171KiB.csv (results.csv of ladder_recv.sh with
the send_errors column of ladder_send_errors.sh). Left panel: fixed packet rate (0.91 Mpps, the per-node rate of the
end-to-end run), so the data rate grows with MTU; right panel: fixed 10 Gbps, so the packet rate falls with MTU.
x: MTU (1.5k = 1500 B), with the target data rate (left) or packet rate (right) under it in gray. y: event loss rate (log), a "0"
row at the bottom for lossless runs. Per frame type (blue 1 MiB synthetic, orange 171 KiB simulated): a line through
the median over the runs (3 per MTU) and a shaded area from the lowest to the highest run. Packets the sender failed
to send (send_errors) are taken out of the loss. Style matches iperf3_baseline_plot.py. Needs matplotlib."""
import csv, sys, os, statistics as st
from collections import defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

FRAME = {"1MiB": ("1 MiB synthetic frames", "#257de0", "o"), "171KiB": ("171 KiB simulated frames", "#f47230", "s")}
ZERO, YMIN, YMAX = 1e-7, 5e-8, 1e-2
SECOND = "#808080"
HDR = 64   # IPv4 20 + UDP 8 + LB 16 + RE 20 B

def load(f):   # -> {mtu: [(loss, rate_gbps, size)]}
    d = defaultdict(list)
    for r in csv.DictReader(open(f)):
        se = int(r.get("send_errors") or 0); s, l = int(r["sent"]), int(r["lost"])
        d[int(r["mtu"])].append((max(l - se, 0) / (s - se) if s > se else 0.0, float(r["rate_gbps"]), int(r["size"])))
    return d

plt.rcParams.update({"font.size": 7, "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
                     "font.family": "serif", "mathtext.fontset": "dejavuserif"})
fig, axes = plt.subplots(1, 2, figsize=(3.5, 1.05), sharey=True)   # 10:3
for ax, sw, title in zip(axes, ("pps", "gbps"), ("Fixed 0.91 Mpps", "Fixed 10 Gbps")):
    for fr, (lab, c, mk) in FRAME.items():
        d = load(os.path.join(sys.argv[2], f"{sw}_{fr}.csv"))
        mtus = sorted(d)
        lo = [max(min(x[0] for x in d[m]), ZERO) for m in mtus]
        hi = [max(max(x[0] for x in d[m]), ZERO) for m in mtus]
        med = [max(st.median(x[0] for x in d[m]), ZERO) for m in mtus]
        ax.fill_between(mtus, lo, hi, color=c, alpha=0.2, linewidth=0, zorder=2)
        ax.plot(mtus, med, color=c, linewidth=1.0, marker=mk, markersize=3.6, markeredgecolor="white",
                markeredgewidth=0.4, zorder=3)
    ax.set_xticks(mtus); ax.set_xticklabels([f"{m / 1000:g}k" for m in mtus], fontsize=6)
    d = load(os.path.join(sys.argv[2], f"{sw}_1MiB.csv"))
    for m in mtus:   # the other rate, from the target: data rate (left) or packet rate of 1 MiB frames (right)
        g, size = d[m][0][1], d[m][0][2]
        txt = f"{g:.0f}" if sw == "pps" else f"{g * 1e9 / 8 / size * -(-size // (m - HDR)) / 1e6:.2f}".lstrip("0")   # .87, no leading 0
        ax.annotate(txt, (m, 0), xycoords=("data", "axes fraction"), xytext=(0, -13), textcoords="offset points",
                    ha="center", va="top", fontsize=5.5, color=SECOND)
    ax.annotate("MTU", (0, 0), xycoords="axes fraction", xytext=(-3, -4.2), textcoords="offset points",
                ha="right", va="top", fontsize=5.5)   # row headers, left of the two x rows
    ax.annotate("Gbps" if sw == "pps" else "Mpps", (0, 0), xycoords="axes fraction", xytext=(-3, -13),
                textcoords="offset points", ha="right", va="top", fontsize=5.5, color=SECOND)
    ax.set_title(title, fontsize=6.5, fontweight="bold", loc="left", pad=3)
    ax.set_yscale("log"); ax.set_ylim(YMIN, YMAX)
    ax.set_yticks([ZERO, 1e-6, 1e-5, 1e-4, 1e-3, 1e-2])
    ax.set_yticklabels(["0", "", "$10^{-5}$", "", "$10^{-3}$", ""])
    ax.axhspan(YMIN, 3e-7, color="#f0f0f0", zorder=0)   # the 0 row
    ax.set_xlim(1000, 9500)
    ax.tick_params(length=2.5, pad=2); ax.tick_params(axis="x", pad=1.5)
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.5); ax.set_axisbelow(True)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
axes[0].set_ylabel("Loss rate", labelpad=2)
h = [Line2D([], [], color=c, marker=mk, markersize=3.6, markeredgecolor="white", markeredgewidth=0.4, linewidth=1.0,
            label=lab) for lab, c, mk in FRAME.values()]
fig.legend(handles=h, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=2, fontsize=6, frameon=False,
           handlelength=1.6, borderpad=0.2, columnspacing=1.2, handletextpad=0.4)
fig.tight_layout(pad=0.3, w_pad=1.8, rect=(0, 0, 1, 0.88))
fig.savefig(sys.argv[1], dpi=300)
print("wrote", sys.argv[1])
