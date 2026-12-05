#!/usr/bin/env python3
"""loss_cause_bar.py [--omit CAUSE ...] [--csv FILE] OUT.(png|pdf|svg) RUN_DIR [RUN_DIR ...]: share of all lost events by cause, over many runs.

Each RUN_DIR is a run folder that scripts/e2sar_live_pipeline.sh leaves in LOGDIR/<run>/, holding one
recv_<host>.log (e2sar_daos_recv 10 s progress lines) and one nic_<host>.log (scripts/e2sar_nicmon.sh 1 s
samples) per receiver. Folders without a nic_<host>.log for every recv_<host>.log are skipped (older runs kept
only before/after counters, which can't be matched to a loss interval).

Every lost event is given a cause with the rules of scripts/e2sar_loss_timeline.py:
  each 10 s interval in which a worker's reassembly loss rose is matched with that worker's counters over
  (previous progress line - 1 s, this progress line]; a counter that rose by n explains at most n lost events,
  in the order IP->UDP drop, NIC port discard, NIC ring full, softnet backlog, socket buffer full; events left
  over are "upstream" when another worker of the same run lost events within 10 s, else "no counter".
  Enqueue loss and failed DAOS writes are their own causes.
In a run with a single receiver nothing can be called upstream: its uncounted losses are "no counter".

Draws one horizontal bar per cause (percent of all lost events; --omit CAUSE, e.g.
--omit 'no counter', leaves a cause's bar out but keeps its events in the total) and prints a per-run
table. Also writes OUT's stem + .csv with the per-run, per-cause counts; --csv FILE redraws from such a file
(run folders may still be added).
Needs Python 3 with numpy and matplotlib. Example:
  scripts/submission-plots/loss_cause_bar.py --omit 'no counter' loss_causes.pdf ~/e2sar_run/lb686/e2sar_lb686_* ~/e2sar_run/lb677/e2sar_lb677_*"""
import sys, re, os, glob, csv, numpy as np, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt

pat = re.compile(r'^(\d+\.\d+) in (\d+) evts.*\| failed (\d+) \| reassembly loss (\d+), enqueue loss (\d+)')
kv = re.compile(r'([A-Za-z_][\w.]*)[=:](-?[\d.]+)')   # nicmon wrote key:value before 2026-11-05, key=value after

def read_nic(fn):
    rows = []
    for line in open(fn):
        f = line.split(None, 1)
        if len(f) < 2 or line.startswith('#'): continue
        d = {k: float(v) for k, v in kv.findall(f[1])}; d['t'] = float(f[0]); rows.append(d)
    keys = set().union(*rows)   # counters added mid-run are 0 before they appear (only their deltas are used)
    return {k: np.array([r.get(k, np.nan) for r in rows]) for k in keys}

def delta(N, k, a, b):
    i = max(np.searchsorted(N['t'], a, 'right') - 1, 0); j = max(np.searchsorted(N['t'], b, 'right') - 1, 0)
    x, y = N[k][i], N[k][j]
    return 0 if np.isnan(x) or np.isnan(y) else y - x

def classify(run_dir):
    recvs = sorted(glob.glob(os.path.join(run_dir, 'recv_*.log')))
    W = []
    for rl in recvs:
        nl = rl.replace('recv_', 'nic_')
        if not os.path.exists(nl): return None
        P = [tuple(float(x) for x in m.groups()) for m in map(pat.match, open(rl)) if m]
        if not P: continue
        P = np.array(P); P = np.vstack([[P[0, 0] - 10, 0, 0, 0, 0], P])
        W.append({'P': P, 'N': read_nic(nl)})
    if not W: return None
    for w in W:
        P, N, ev = w['P'], w['N'], []
        for k in range(1, len(P)):
            dl = P[k, 3] - P[k - 1, 3]
            if dl <= 0: continue
            a, b = P[k - 1, 0] - 1, P[k, 0]
            g = lambda c: delta(N, c, a, b) if c in N else 0
            ipnd = g('Ip.InReceives') - g('Ip.InDelivers')
            drops = [('IP->UDP drop', ipnd if ipnd > 2000 else 0), ('NIC port discard', g('rx_discards_phy')),
                     ('NIC ring full', g('rx_out_of_buffer')), ('softnet backlog', g('softnet.dropped')),
                     ('socket buffer full', g('Udp.RcvbufErrors') or g('RcvbufErrors'))]
            left = dl
            for c, n in drops:
                if n > 0 and left > 0:
                    m = min(left, n); ev.append([b, m, c]); left -= m
            if left > 0: ev.append([b, left, None])
        for col, c in ((4, 'enqueue loss'), (2, 'failed DAOS write')):
            d = np.diff(P[:, col]); ev += [[P[k + 1, 0], d[k], c] for k in np.nonzero(d > 0)[0]]
        w['ev'] = ev
    for w in W:
        for e in w['ev']:
            if e[2] is None:
                other = any(abs(o[0] - e[0]) <= 10 for v in W if v is not w for o in v['ev'])
                e[2] = 'upstream' if other else 'no counter'
    tot = {}
    for w in W:
        for _, n, c in w['ev']: tot[c] = tot.get(c, 0) + int(n)
    received = int(sum(w['P'][-1, 1] for w in W))
    return {'workers': len(W), 'received': received, 'lost': tot}

labels = {'NIC port discard': 'NIC port discard\n(rx_discards_phy)', 'upstream': 'WAN before receivers',
          'IP->UDP drop': 'Kernel IP→UDP drop', 'no counter': 'No counter change\n(only this worker lost)',
          'NIC ring full': 'NIC ring full\n(rx_out_of_buffer)', 'socket buffer full': 'Socket buffer full\n(RcvbufErrors)',
          'softnet backlog': 'softnet backlog', 'enqueue loss': 'Enqueue loss', 'failed DAOS write': 'Failed DAOS write'}

args, omit = sys.argv[1:], set()
while '--omit' in args:   # --omit CAUSE: no bar for it (shares stay out of all lost events)
    i = args.index('--omit'); omit.add(args[i + 1]); del args[i:i + 2]
csv_in = None
if '--csv' in args:   # --csv FILE: redraw from a .csv this script wrote earlier instead of from run folders
    i = args.index('--csv'); csv_in = args[i + 1]; del args[i:i + 2]
out, dirs = args[0], args[1:]
runs = []
if csv_in:
    for row in csv.DictReader(open(csv_in)):
        runs.append((row['run'], {'workers': int(row['workers']), 'received': int(row['received']),
                                  'lost': {c: int(row[c]) for c in labels if int(row.get(c) or 0)}}))
for d in dirs:
    r = classify(d)
    name = os.path.basename(os.path.normpath(d))
    if r is None: print(f'skip {name}: no recv/nic log pair'); continue
    runs.append((name, r))

causes = list(labels)
total = {c: sum(r['lost'].get(c, 0) for _, r in runs) for c in causes}
all_lost = sum(total.values())
print(f"{'run':40s} {'workers':>7s} {'received':>12s} {'lost':>8s}  causes")
for name, r in runs:
    print(f"{name:40s} {r['workers']:7d} {r['received']:12d} {sum(r['lost'].values()):8d}  {r['lost']}")
print(f"{'all':40s} {'':7s} {sum(r['received'] for _, r in runs):12d} {all_lost:8d}")
for c in causes:
    if total[c]: print(f'  {c:20s} {total[c]:8d} {100 * total[c] / all_lost:6.2f}%')

if not csv_in:
  with open(os.path.splitext(out)[0] + '.csv', 'w', newline='') as f:
    wr = csv.writer(f); wr.writerow(['run', 'workers', 'received'] + causes)
    for name, r in runs: wr.writerow([name, r['workers'], r['received']] + [r['lost'].get(c, 0) for c in causes])

shown = sorted((c for c in causes if total[c] and c not in omit), key=lambda c: total[c])
pct = [100 * total[c] / all_lost for c in shown]
INK, MUTED, GRID, BAR = '#0b0b0b', '#52514e', '#e4e3df', '#eb6834'   # same as the paper's other figures
COL_W = 3.5   # inches, one IEEE column
plt.rcParams.update({'font.family': 'serif', 'font.serif': ['Times New Roman', 'Times', 'Nimbus Roman', 'STIXGeneral'],
                     'mathtext.fontset': 'stix', 'font.size': 9, 'axes.labelsize': 9, 'xtick.labelsize': 9,
                     'ytick.labelsize': 9, 'axes.linewidth': 0.6, 'xtick.major.width': 0.6,
                     'pdf.fonttype': 42, 'ps.fonttype': 42})
fig, ax = plt.subplots(figsize=(COL_W, 0.3 * len(shown) + 0.45))
ax.barh(range(len(shown)), pct, height=0.6, color=BAR)
for i, (c, p) in enumerate(zip(shown, pct)):
    ax.text(p + 1.2, i, f'{p:.1f}%' if p >= 0.1 else '<0.1%', va='center', color=INK, fontsize=9)
ax.set_yticks(range(len(shown)), [labels[c] for c in shown], color=INK)
ax.set_xlim(0, 100); ax.set_xlabel('Share of all lost events (%)', color=INK)
ax.xaxis.grid(True, color=GRID, lw=0.5); ax.set_axisbelow(True)
for sp in ('top', 'right', 'left'): ax.spines[sp].set_visible(False)
ax.spines['bottom'].set_color(MUTED); ax.tick_params(axis='y', length=0); ax.tick_params(axis='x', colors=MUTED)
fig.savefig(out, bbox_inches='tight', pad_inches=0.02)   # crop the white margins
print(out)
