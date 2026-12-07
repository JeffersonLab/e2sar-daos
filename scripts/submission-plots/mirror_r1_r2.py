#!/usr/bin/env python3
"""mirror_r1_r2.py OUT.(png|pdf) IPERF_PER_RUN.csv R2_RESULTS.csv: R1 (paced iperf3 UDP) vs R2 (E2SAR, reassemble only).

One panel per MTU, a log loss axis in two directions from a shared "0" line: up, iperf3 packet loss rate; down, E2SAR
event loss rate (one lost packet loses its whole frame). x: the packet rate the receiver node took in (Mpps), iperf3
from its receiver count (runs whose sender stalled below 90% of the target are left out), E2SAR from ingest_gbps x
packets per frame / frame bytes. Each: a line through the median over the runs at each rate and a shaded band from
the lowest to the highest run. Loss of packets the E2SAR sender failed to send (send_errors) is taken out. Style
matches ladder_gbps_ratio.py. Needs matplotlib."""
import csv, sys, math, statistics as st
from collections import defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

COLOR = {9000: "#257de0", 1500: "#f47230"}
FRAMES = {9000: "1 MiB synthetic", 1500: "171 KiB simulated"}
PAYLOAD = {m: m - 64 for m in (1500, 9000)}
FLOOR = -7   # log10 of the "0" line: zero loss and anything below 1e-7 sit on it
TOP = -1     # log10 of the axis end on both sides (10^-1)
MIN_FRAC = 0.9

def t(l):   # distance from the 0 line in decades
    return (max(math.log10(l), FLOOR) if l > 0 else FLOOR) - FLOOR

r1 = defaultdict(list)   # mtu -> target -> [(recv Mpps, loss)]
r1 = defaultdict(lambda: defaultdict(list))
for r in csv.DictReader(open(sys.argv[2])):
    if r["err"] or float(r["sent_mpps"]) < MIN_FRAC * float(r["m"]):
        continue
    r1[int(r["mtu"])][float(r["m"])].append((float(r["recv_mpps"]), float(r["loss"])))
r2 = defaultdict(lambda: defaultdict(list))
for r in csv.DictReader(open(sys.argv[3])):
    mtu, size = int(r["mtu"]), int(r["size"])
    se = int(r.get("send_errors") or 0); sent, lost = int(r["sent"]), int(r["lost"])
    loss = max(lost - se, 0) / (sent - se) if sent > se else 0.0
    mpps = float(r["ingest_gbps"]) * 1e9 / 8 / size * -(-size // PAYLOAD[mtu]) / 1e6
    r2[mtu][float(r["rate_gbps"])].append((mpps, loss))

plt.rcParams.update({"font.size": 7, "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
                     "font.family": "serif", "mathtext.fontset": "dejavuserif"})
fig, axes = plt.subplots(1, 2, figsize=(3.5, 1.7), sharey=True)

def area(ax, mtu, groups, sign, marker, alpha):
    pts = []
    for k in sorted(groups):
        xs = [p[0] for p in groups[k]]; ls = [p[1] for p in groups[k]]
        pts.append((st.median(xs), t(st.median(ls)), t(min(ls)), t(max(ls))))
    pts.sort()
    x = [p[0] for p in pts]
    ax.fill_between(x, [sign * p[2] for p in pts], [sign * p[3] for p in pts], color=COLOR[mtu], alpha=alpha,
                    linewidth=0, zorder=2)
    ax.plot(x, [sign * p[1] for p in pts], color=COLOR[mtu], linewidth=1.0, marker=marker, markersize=3,
            markeredgecolor="white", markeredgewidth=0.4, zorder=3)

span = TOP - FLOOR
for ax, mtu in zip(axes, (9000, 1500)):
    area(ax, mtu, r1[mtu], 1, "o", 0.25)
    area(ax, mtu, r2[mtu], -1, "s", 0.15)
    ax.axhline(0, color="black", linewidth=0.6, zorder=1)
    ax.text(0.98, 0.97, "iperf3 packet loss", transform=ax.transAxes, ha="right", va="top", fontsize=5.5,
            color="#555555")
    ax.text(0.98, 0.03, "E2SAR event loss", transform=ax.transAxes, ha="right", va="bottom", fontsize=5.5,
            color="#555555")
    ax.set_title(f"MTU {mtu}, {FRAMES[mtu]}", fontsize=6, color=COLOR[mtu], fontweight="bold", loc="left", pad=3)
    ax.set_xlim(0, None); ax.set_xlabel("Mpps received", labelpad=1.5)
    ax.tick_params(length=2.5, pad=2)
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.5); ax.set_axisbelow(True)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
dec = [2, 4, 6]   # decades from the 0 line: 10^-5, 10^-3, 10^-1
axes[0].set_yticks([-d for d in dec[::-1]] + [0] + dec)
lab = lambda d: f"$10^{{{FLOOR + d}}}$"
axes[0].set_yticklabels([lab(d) for d in dec[::-1]] + ["0"] + [lab(d) for d in dec])
axes[0].set_ylim(-span - 0.3, span + 0.3)
axes[0].set_ylabel("R1 vs. R2 loss rate", labelpad=2)
fig.tight_layout(pad=0.3, w_pad=0.8)
fig.savefig(sys.argv[1], dpi=300)
print("wrote", sys.argv[1])
