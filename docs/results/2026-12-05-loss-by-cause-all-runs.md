---
type: Result
title: "Events lost in reassembly by cause, over every cross-facility run with 1 s NIC samples (analysis, 2026-12-05)"
description: "The loss-by-cause rules of scripts/e2sar_loss_timeline.py applied to all 12 live-pipeline runs on LB 677, 682 and 686 (2026-11-05 to 11-12) that kept recv_<host>.log and 1 s nic_<host>.log for every receiver: 195.7M events received, 34,044 lost in reassembly. 75.9% NIC port discards (rx_discards_phy), 23.1% upstream (another worker lost at the same time, no counter moved), 0.95% kernel IP->UDP drops, 0.04% no counter. 0 lost to socket buffers, NIC rings, softnet, enqueue or failed DAOS writes. 34,035 of the 34,044 lost events are in the three two-receiver LB 686 runs at 20.9-45 Gbps. Only reassembly loss is attributed: event numbers that never arrived at all are not in it. Data for CCGrid27 Fig. loss-causes; new script scripts/submission-plots/loss_cause_bar.py."
tags: [lb, ejfat, lux, olcf, perlmutter, nersc, ebpf-testbed, sc-demo, sc26, two-receivers, e2sar_daos_recv, loss, rx_discards_phy, nic, wan, monitoring, analysis, summary, ccgrid27]
sources:
  - { id: script, resource: "../../scripts/submission-plots/loss_cause_bar.py", title: "loss_cause_bar.py" }
  - { id: data, resource: "../../scripts/submission-plots/data/loss_causes.csv", title: "Per-run, per-cause counts" }
  - { id: rules, resource: "2026-11-12-045334UTC-lb686-two-workers-10tb.md", title: "LB 686 20.9 Gbps run: the attribution rules, first applied" }
  - { id: summary, resource: "2026-11-12-rate-summary.md", title: "Rates and losses by setting" }
---

# Events lost in reassembly by cause, over every cross-facility run (analysis, 2026-12-05)

**Objective.** One answer, across all cross-facility runs, to "where are events lost on the DAOS worker nodes?". This is the CCGrid27 paper's Sec. V-C *Event Loss Attribution* (Fig. `fig:loss-causes`, `figures/res-loss-causes.pdf`). Each run's own page already has its breakdown ([LB 686 20.9 Gbps](2026-11-12-045334UTC-lb686-two-workers-10tb.md), [LB 686 40.8 Gbps](2026-11-12-203725UTC-lb686-40gbps-10tb.md)); this page pools them.

**Short answer.** Of 34,044 events lost in reassembly out of 195.7M, **76% were NIC port discards** and **23% were lost before the receivers** (upstream). The kernel dropping packets between IP and UDP explains 1%. Nothing was lost to socket buffers, NIC rings, softnet, the enqueue to the DAOS threads, or DAOS writes.

![Horizontal bars, percent of all lost events: NIC port discard (rx_discards_phy) 75.9%, upstream loss 23.1%, kernel IP→UDP drop 0.95%; socket buffer, NIC ring, softnet, enqueue and DAOS at 0](../images/2026-12-05-loss-by-cause-all-runs.png)

## 1. Method

`loss_cause_bar.py` reads, per run, each receiver's `recv_<host>.log` (10 s progress lines of `e2sar_daos_recv`) and `nic_<host>.log` (1 s samples from `scripts/e2sar_nicmon.sh`), as `scripts/e2sar_live_pipeline.sh` leaves them. Runs without a 1 s NIC log for every receiver are skipped (older runs kept only before/after counters). The rules are those of `scripts/e2sar_loss_timeline.py`:

- For each 10 s interval in which a worker's reassembly loss rose, take that worker's counters over (previous progress line − 1 s, this line]. A counter that rose by *n* explains at most *n* lost events, in the order: kernel IP→UDP drop (NIC packets − UDP datagrams), NIC port discard (`rx_discards_phy`), NIC ring full (`rx_out_of_buffer`), softnet backlog, socket buffer full (`Udp.RcvbufErrors`).
- Events left over are **upstream** if another worker of the same run lost events within 10 s (the cause sits before both), else **no counter**. With one receiver nothing can be upstream.
- Enqueue loss and failed DAOS writes are counted from the receiver's own counters.

**Limits.** Only events lost *in reassembly* (some fragments arrived) are attributed. Event numbers that never arrived at all (e.g. the 536 events of [LB 677 run 1](2026-11-05-194730UTC-lb677-run1-evio.md), the 1,136-event gap of the [`--live-rm` run](2026-11-12-004630UTC-lb686-live-rm.md)) are not in these counts. One NIC packet dropped can lose one event, so the counters give an upper bound for each cause, applied in a fixed order.

## 2. The runs

| Run | Receivers | Events received | Lost in reassembly | NIC port discard | Upstream | IP→UDP drop | No counter |
|---|---|---|---|---|---|---|---|
| `e2sar_lb677_1793905825` (LB 677 run 1) | 2 | 17,019,790 | 2 | | | | 2 |
| `e2sar_lb677_1793909535` (LB 677 run 2) | 2 | 33,989,061 | 4 | | | | 4 |
| `e2sar_lb686_1794434906` | 1 | 14,113 | 2 | | | | 2 |
| `e2sar_lb686_1794441647` | 1 | 19,690,897 | 0 | | | | |
| `e2sar_lb686_1794444385` (`--live-rm`) | 1 | 34,209,154 | 1 | | | 1 | |
| `e2sar_lb686_1794459212` (20.9 Gbps, 10 TB) | 2 | 58,666,598 | 1,597 | 933 | 581 | 77 | 6 |
| `e2sar_lb686_1794515182` (~45 Gbps sent, 7 min) | 2 | 5,615,692 | 3,442 | 2,072 | 1,305 | 65 | |
| `e2sar_lb686_1794515844` (40.8 Gbps, 10 TB) | 2 | 26,504,688 | 28,996 | 22,833 | 5,981 | 182 | |
| **All** | | **195,709,993** | **34,044** | **25,838 (75.9%)** | **7,867 (23.1%)** | **325 (0.95%)** | **14 (0.04%)** |

Also read and empty (0 events received): `e2sar_lb677_1793982005` and three LB 682 runs (`e2sar_perlmutter_lb682_1794356556`, `…1794360173`, `…1794396455`). The paper figure is drawn with `--omit 'no counter'` (its 14 events stay in the total).

## 3. Reading it

1. **The receivers lose events at the NIC port, in bursts.** 34,035 of the 34,044 lost events are in the three two-receiver LB 686 runs at 20.9–45 Gbps, and within them the losses come as steps in the cumulative loss, with `rx_discards_phy` in the same seconds. The [receiver-capacity ladder](2026-12-05-receiver-capacity-ladder.md) and the [MTU sweep](2026-12-05-mtu-sweep-via-lb.md) reproduce the same NIC port discards on one node with synthetic senders.
2. **Nothing behind the NIC is a bottleneck at these rates:** no socket buffer, ring, softnet, enqueue or DAOS loss in any run.
3. **Upstream** losses hit both workers at once with no counter moving on either, so they happen before the receivers: on the WAN path B → A, in the LB, or at the sender.

## 4. Reproducing

```bash
# run folders from the live pipeline (LOGDIR/<run>/ with recv_<host>.log and nic_<host>.log)
scripts/submission-plots/loss_cause_bar.py --omit 'no counter' loss_causes.pdf \
    ~/e2sar_run/lb686/e2sar_lb686_* ~/e2sar_run/lb677/e2sar_lb677_* ~/e2sar_run/perlmutter/e2sar_perlmutter_lb682_*
# -> loss_causes.pdf and loss_causes.csv; redraw from the kept counts without the run folders:
scripts/submission-plots/loss_cause_bar.py --omit 'no counter' --csv scripts/submission-plots/data/loss_causes.csv out.png
```
