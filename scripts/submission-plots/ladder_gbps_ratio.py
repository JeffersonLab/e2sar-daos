#!/usr/bin/env python3
"""ladder_gbps_ratio.py OUT.(png|pdf) BASE_RESULTS.csv OTHER_RESULTS.csv [FIRST_FRAME.csv]: OTHER vs. BASE ladder
steps (any two of R2 dryrun, R3 daos, R4 lb; the step is read from the files). Written for R4/R3: the receiver's ingest rate writing to DAOS
through the load balancer (R4, step lb) over the same node to node (R3, step daos), per rate set.

Runs are paired by rep (run k of R3 with run k of R4 at the same MTU and rate). One panel per MTU with a y axis
in two directions from 0: below, how much lower R4's ingest rate was, (1 - R4/R3) in % (K units per %); above,
how much later its first frame came, R4 - R3 in s. Each: a line through the median over the pairs at each rate
set and a shaded band from the lowest to the highest pair. Left panel MTU 9000 (1 MiB synthetic frames), right MTU 1500
(171 KiB simulated frames); a line marks 1 (no difference). With FIRST_FRAME.csv (tag, step, mtu, rate_gbps, rep,
first_s, recv_window_s, from each run's recv.log "First event received ... s after start"), a second row shows how
much later the first frame reached the receiver through the LB: R4 - R3, paired by rep (median line, band lowest to
highest pair); a run whose first frame came after LATE s (its sender started late by hand) is not paired.
Style matches ladder_bars.py. Needs matplotlib."""
import csv, sys, statistics as st
from collections import defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

COLOR = {9000: "#257de0", 1500: "#f47230"}
FRAMES = {9000: "1 MiB synthetic", 1500: "171 KiB simulated"}

STEP_NAME = {"dryrun": "R2", "daos": "R3", "lb": "R4"}

def load(f):   # -> (step, {(mtu, rate, rep): ingest Gbps})
    d, step = {}, None
    for r in csv.DictReader(open(f)):
        step = r["step"]
        if r.get("ingest_gbps"):
            d[(int(r["mtu"]), float(r["rate_gbps"]), int(r["rep"]))] = float(r["ingest_gbps"])
    return step, d

(sa, r3), (sb, r4) = load(sys.argv[2]), load(sys.argv[3])   # base step, compared step
ratio = defaultdict(list)   # (mtu, rate) -> [R4/R3 per rep]
for k, v in r3.items():
    if k in r4 and v > 0:
        ratio[k[:2]].append(r4[k] / v)

first = {}   # (mtu, step, rate, rep) -> first frame s after the receiver started
if len(sys.argv) > 4:
    for r in csv.DictReader(open(sys.argv[4])):
        if r["first_s"]:
            first[(int(r["mtu"]), r["step"], float(r["rate_gbps"]), int(r["rep"]))] = float(r["first_s"])
LATE = 30   # s; a run whose first frame came later than this had its sender started late by hand: not paired
delay = defaultdict(list)   # (mtu, rate) -> [R4 - R3 first frame s, per rep]
for (m, step, rate, rep), v in first.items():
    if step == sa and (m, sb, rate, rep) in first and v < LATE and first[(m, sb, rate, rep)] < LATE:
        delay[(m, rate)].append(first[(m, sb, rate, rep)] - v)
SHADE = {9000: {"daos": "#5a9ee8", "lb": "#1a5fb0"}, 1500: {"daos": "#f4894f", "lb": "#b8501a"}}

plt.rcParams.update({"font.size": 7, "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
                     "font.family": "serif", "mathtext.fontset": "dejavuserif"})
# One panel per MTU, a y axis in two directions from 0: up, how much later the first frame came through the LB
# (R4 - R3, s); down, how much lower R4's ingest rate was ((1 - R4/R3) x 100, %), drawn at K units per %.
short = {k: [(1 - v) * 100 for v in vs] for k, vs in ratio.items()}
# The y range follows the data, so a small difference still fills the panel. UP: s above the line, DOWN: % below.
# K (units per %) makes the two halves the same height. A negative value (the compared step was earlier or faster)
# crosses the line, so each half also has room for the other's overshoot.
from matplotlib.ticker import MaxNLocator
def extent(vals):   # half height: the largest |value|, but a lone pair over 2.5x the next one is clipped (and labeled)
    a = sorted((abs(v) for v in vals), reverse=True) + [0.0, 0.0]
    return max(a[1] if a[0] > 2.5 * a[1] else a[0], 0.05) * 1.15
UP = extent([v for vs in delay.values() for v in vs])
DOWN = extent([v for vs in short.values() for v in vs])
K = UP / DOWN   # same height for both halves; a value of the other sign crosses the line and still fits
LIM = UP * 1.12
import os
if os.environ.get("GRID"):   # 2x2: rows first frame (s) and ingest (%), both signed around 0; columns MTU
    from matplotlib.lines import Line2D
    rows = [(delay, f"First frame\n{STEP_NAME[sb]} $-$ {STEP_NAME[sa]} (s)", "o", " s", 1.0, 0.25),
            ({k: [-v for v in vs] for k, vs in short.items()},
             f"Ingest rate\n{STEP_NAME[sb]} vs. {STEP_NAME[sa]} (%)", "D", "%", 1.0, 0.2)]
    fig, axes = plt.subplots(2, 2, figsize=(3.5, 1.75), sharey="row", sharex="col")   # 6:3
    for i, (data, ylab, mk, unit, _, alpha) in enumerate(rows):
        lim = extent([v for vs in data.values() for v in vs]) * 1.12
        for j, mtu in enumerate((9000, 1500)):
            ax = axes[i][j]
            rates = sorted(r for m, r in ratio if m == mtu)
            pts = [(r, st.median(data[(mtu, r)]), min(data[(mtu, r)]), max(data[(mtu, r)])) for r in rates
                   if data.get((mtu, r))]
            c = lambda v: max(-lim, min(lim, v))
            xs = [p[0] for p in pts]
            ax.fill_between(xs, [c(p[2]) for p in pts], [c(p[3]) for p in pts], color=COLOR[mtu], alpha=alpha,
                            linewidth=0, zorder=2)
            ax.plot(xs, [c(p[1]) for p in pts], color=COLOR[mtu], linewidth=1.0, marker=mk, markersize=4.2,
                    markeredgecolor="white", markeredgewidth=0.5, zorder=3)
            for r, _, lo, hi in pts:   # a pair beyond the axis: its value at the edge
                for v in (lo, hi):
                    if abs(v) > lim:
                        y = lim if v > 0 else -lim
                        ax.annotate(f"{v:+.1f}{unit}", (r, y), xytext=(3, -1 if y > 0 else 1),
                                    textcoords="offset points", ha="left", va="top" if y > 0 else "bottom",
                                    fontsize=5, color=COLOR[mtu])
            ax.axhline(0, color="black", linewidth=0.6, zorder=1)
            ax.set_ylim(-lim, lim)
            ax.yaxis.set_major_locator(MaxNLocator(3, symmetric=True))
            ax.yaxis.set_major_formatter(lambda v, _: f"{v:+g}" if v else "0")
            if i == 0:
                ax.set_title(f"MTU {mtu}, {FRAMES[mtu]}", fontsize=5.5, color=COLOR[mtu], fontweight="bold",
                             loc="left", pad=3)
            else:
                ax.set_xticks(rates); ax.set_xticklabels([f"{r:g}" for r in rates])
                ax.set_xlabel("Target Gbps", labelpad=1.5)
            ax.set_xlim(0, max(rates) * 1.06)
            ax.tick_params(length=2.5, pad=2)
            ax.grid(axis="y", color="#e6e6e6", linewidth=0.5); ax.set_axisbelow(True)
            for s_ in ("top", "right"):
                ax.spines[s_].set_visible(False)
        axes[i][0].set_ylabel(ylab, labelpad=2, fontsize=6)
    hl = lambda mk, lab: Line2D([], [], color="#555555", marker=mk, markersize=4, markeredgecolor="white",
                                markeredgewidth=0.5, linewidth=1.0, label=lab)
    fig.legend(handles=[hl("o", f"First frame time, {STEP_NAME[sb]} $-$ {STEP_NAME[sa]}"),
                        hl("D", f"Ingest rate, {STEP_NAME[sb]}/{STEP_NAME[sa]} $-$ 1")],
               loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=2, fontsize=6, frameon=False, handlelength=1.6,
               borderpad=0.2, columnspacing=1.2, handletextpad=0.4)
    fig.tight_layout(pad=0.3, w_pad=0.8, h_pad=0.4, rect=(0, 0, 1, 0.91))
    fig.savefig(sys.argv[1], dpi=300)
    print("wrote", sys.argv[1]); sys.exit(0)
fig, axes = plt.subplots(1, 2, figsize=(3.5, 1.7), sharey=True)

MARK = {1: "o", -1: "D"}
def area(ax, mtu, rates, data, sign, alpha, unit):   # median line, shaded lowest-to-highest band, x = rate set
    pts = [(r, st.median(data[(mtu, r)]), min(data[(mtu, r)]), max(data[(mtu, r)])) for r in rates if data.get((mtu, r))]
    xs = [p[0] for p in pts]
    c = lambda v: max(-LIM, min(LIM, sign * v))
    ax.fill_between(xs, [c(p[2]) for p in pts], [c(p[3]) for p in pts], color=COLOR[mtu], alpha=alpha,
                    linewidth=0, zorder=2)
    ax.plot(xs, [c(p[1]) for p in pts], color=COLOR[mtu], linewidth=1.0, marker=MARK[sign],
            markersize=4.2, markeredgecolor="white", markeredgewidth=0.5, zorder=3)
    for r, _, lo, hi in pts:   # a pair beyond the axis: its value at the edge
        for v in (lo, hi):
            if abs(sign * v) > LIM:
                y = LIM if sign * v > 0 else -LIM
                ax.annotate(f"{v / (K if unit == '%' else 1):+.1f}{' ' if unit == 's' else ''}{unit}", (r, y),
                            xytext=(0, -2 if y > 0 else 2), textcoords="offset points", ha="center",
                            va="top" if y > 0 else "bottom", fontsize=5, color=COLOR[mtu])

for ax, mtu in zip(axes, (9000, 1500)):
    rates = sorted(r for m, r in ratio if m == mtu)
    if delay:
        area(ax, mtu, rates, delay, 1, 0.25, "s")
    area(ax, mtu, rates, {k: [v * K for v in vs] for k, vs in short.items()}, -1, 0.15, "%")
    ax.axhline(0, color="black", linewidth=0.6, zorder=1)
    ax.set_title(f"MTU {mtu}, {FRAMES[mtu]}", fontsize=6, color=COLOR[mtu], fontweight="bold", loc="left", pad=3)
    ax.set_xticks(rates); ax.set_xticklabels([f"{r:g}" for r in rates]); ax.set_xlim(0, max(rates) * 1.06)
    ax.set_xlabel("Target Gbps", labelpad=1.5)
    ax.tick_params(length=2.5, pad=2)
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.5); ax.set_axisbelow(True)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
up = [u for u in MaxNLocator(3).tick_values(0, UP) if 0 < u <= LIM]
down = [d for d in MaxNLocator(3).tick_values(0, DOWN) if 0 < K * d <= LIM]
axes[0].set_yticks([-K * d for d in down[::-1]] + [0] + up)
axes[0].set_yticklabels([f"{d:g}%" for d in down[::-1]] + ["0"] + [f"{u:g} s" for u in up])
axes[0].set_ylim(-LIM, LIM)
from matplotlib.lines import Line2D
fig.legend(handles=[Line2D([], [], color="#555555", marker=MARK[1], markersize=4, markeredgecolor="white",
                           markeredgewidth=0.5, linewidth=1.0, label="First frame later (s, up)"),
                    Line2D([], [], color="#555555", marker=MARK[-1], markersize=4, markeredgecolor="white",
                           markeredgewidth=0.5, linewidth=1.0, label="Ingest rate lower (%, down)")],
           loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=2, fontsize=6, frameon=False, handlelength=1.6,
           borderpad=0.2, columnspacing=1.2, handletextpad=0.4)
axes[0].set_ylabel(f"{STEP_NAME[sb]} vs. {STEP_NAME[sa]}", labelpad=2)
fig.tight_layout(pad=0.3, w_pad=0.8, rect=(0, 0, 1, 0.9))
fig.savefig(sys.argv[1], dpi=300)
print("wrote", sys.argv[1])
