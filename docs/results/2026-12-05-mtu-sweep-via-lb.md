---
type: Result
title: "MTU sweep through the LB into DAOS, 1500 to 9000 B, at a fixed packet rate and at a fixed data rate (2026-12-05)"
description: "R4 of the receiver-capacity ladder (ebpf2203 -> LB 705 -> e2sar_daos_recv on ebpf2201 -> sc-demo) at MTU 1500, 3000, 4500, 6000, 7500 and 9000, with 1 MiB synthetic and 171 KiB simulated events, 60 s and 3 runs per point (72 runs). At the end-to-end run's 0.91 Mpps per node, MTU 1500 (10.4 Gbps) is lossless; from MTU 3000 (21 Gbps) 1 MiB events lose ~2-14e-5 (worst run 6e-3), 171 KiB events from MTU 4500 (31 Gbps) ~2-5e-5. At a fixed 10 Gbps, where the packet rate falls 6x from 1500 to 9000, 1 MiB events still lose ~5e-5 from MTU 4500 and 171 KiB events only at 9000. So loss grows with the MTU and the event's packet train, not with the packet rate: every reassembly loss comes with NIC port discards (rx_discards_phy). Raising the return-path MTU raises the data rate per packet, at a ~1e-5 to 1e-4 loss cost on this NIC. New script scripts/submission-plots/mtu_sweep_plot.py."
tags: [ebpf-testbed, e2sar_daos_recv, e2sar_perf, lb, ejfat, sc-demo, mtu, packet-rate, loss, rx_discards_phy, nic, sweep, receiver-capacity, ccgrid27, todo]
sources:
  - { id: ladder, resource: "2026-12-05-receiver-capacity-ladder.md", title: "Receiver-capacity ladder (setup, R4)" }
  - { id: e2e, resource: "2026-11-12-045334UTC-lb686-two-workers-10tb.md", title: "LB 686, 20.9 Gbps at MTU 1500, 0.91 Mpps per node" }
  - { id: scripts, resource: "../../scripts/submission-plots/", title: "ladder_mtu_sweep.sh, ladder_grid.sh (SWEEP), mtu_sweep_plot.py, ladder_table.py" }
---

# MTU sweep through the LB into DAOS (2026-12-05)

**Objective.** The [LB 686 end-to-end run](2026-11-12-045334UTC-lb686-two-workers-10tb.md) used MTU 1500 on the return path and reached 0.91 Mpps per worker node. Would a larger MTU raise the rate without more loss? Two sweeps over the MTU separate the two things a larger MTU changes:

- **Fixed packet rate, 0.91 Mpps per node** (the end-to-end run's): the data rate grows with the MTU, from 10.5 Gbps at 1500 to 65 Gbps at 9000. Does the node keep 0.91 Mpps when each packet is bigger?
- **Fixed data rate, 10 Gbps**: the packet rate falls with the MTU, from 0.87 Mpps at 1500 to 0.14 Mpps at 9000. Does a lower packet rate with bigger packets lose less?

Run as step R4 of the [receiver-capacity ladder](2026-12-05-receiver-capacity-ladder.md), right after it, and on the same setup (§1 there): ebpf2203 → **LB 705** → `e2sar_daos_recv` on ebpf2201 → pool `sc-demo`, one container per run, destroyed after it.

**Short answer.** MTU 1500 is lossless in both sweeps for both event sizes. Above it, loss appears even where the packet rate *falls*: at a fixed 10 Gbps, 1 MiB events lose ~5×10⁻⁵ from MTU 4500 at 0.28 Mpps and below, while MTU 1500 at 0.87 Mpps loses nothing. Every reassembly loss comes with NIC port discards. So the loss follows the size of the packets and the length of an event's back-to-back packet train, not the packet rate. 171 KiB events (20 packets at MTU 9000) tolerate a larger MTU than 1 MiB events (118 packets). A larger return-path MTU would raise the data rate at the same packet rate, at a cost of ~10⁻⁵–10⁻⁴ of the events on this NIC.

## 1. The runs

| | |
|---|---|
| When (UTC, 2026-12-05) | 0.91 Mpps: 19:44–20:42; 10 Gbps: 20:44–21:37 |
| MTU | 1500, 3000, 4500, 6000, 7500, 9000 (`e2sar_perf --mtu`; interface MTU 9000 on both nodes and the LB path) |
| Events | 1 MiB (1,048,576 B, synthetic) and 171 KiB (175,104 B, the size of the end-to-end run's frames) |
| Rate | 0.91 Mpps: `rate = 0.91 Mpps × (MTU − 64 B) × 8` (64 B = IPv4 20 + UDP 8 + LB 16 + RE 20 headers): 10.45, 21.37, 32.29, 43.21, 54.13, 65.05 Gbps. 10 Gbps: the same at every MTU |
| Per point | 60 s of sending, 3 runs; 72 runs in all (`~/e2sar_run/ladder_mtu_{pps,gbps}_{1MiB,171KiB}/lb/`) |

Loss as in the ladder: (events sent − committed − send errors) / (sent − send errors). Two runs had `sendmsg` EPERM errors on the sender (1 MiB, MTU 9000, 10 Gbps run 3: 86; 171 KiB, MTU 9000, 0.91 Mpps run 3: 3).

## 2. Results

![Left, fixed 0.91 Mpps: loss rate by MTU 1.5k to 9k (Gbps 10 to 65 below), 1 MiB line 0 at 1.5k and ~1e-4 from 3k; 171 KiB line 0 to 3k, ~3e-5 from 4.5k. Right, fixed 10 Gbps (Mpps .87 to .14 below): 1 MiB 0 to 3k then ~6e-5; 171 KiB 0 to 7.5k, ~4e-6 at 9k with a range to 1e-3](../images/2026-12-05-mtu-sweep.png)

Median loss over 3 runs (lossless runs in brackets):

| MTU | 0.91 Mpps: Gbps (1 MiB) | 1 MiB | 171 KiB | 10 Gbps: Mpps | 1 MiB | 171 KiB |
|---|---|---|---|---|---|---|
| 1500 | 10.4 | **0 (3/3)** | **0 (3/3)** | 0.87 | **0 (3/3)** | **0 (3/3)** |
| 3000 | 21.3 | 3.9×10⁻⁵ (1/3) | **0 (3/3)** | 0.43 | **0 (3/3)** | **0 (3/3)** |
| 4500 | 32.2 | 2.2×10⁻⁵ (1/3), max 1.5×10⁻³ | 4.8×10⁻⁵ (0/3) | 0.28 | 4.2×10⁻⁵ (0/3) | **0 (3/3)** |
| 6000 | 42.9 | 1.1×10⁻⁴ (0/3), max 6.0×10⁻³ | 2.5×10⁻⁵ (0/3) | 0.21 | 7.0×10⁻⁵ (0/3), max 1.4×10⁻³ | **0 (3/3)** |
| 7500 | 53.9 | 1.4×10⁻⁴ (0/3), max 2.2×10⁻³ | 3.2×10⁻⁵ (0/3) | 0.17 | 7.0×10⁻⁵ (0/3) | **0 (3/3)** |
| 9000 | 64.6 | 5.6×10⁻⁵ (0/3) | 2.3×10⁻⁵ (0/3), max 1.1×10⁻³ | 0.14 | 5.6×10⁻⁵ (1/3) | 4.7×10⁻⁶ (1/3), max 1.3×10⁻³ |

Ingest Gbps and packet rates measured on the receiver are in §4; at 0.91 Mpps the node took 0.86–0.91 Mpps at every MTU.

**Where the events were lost**

- **NIC port discards.** Every run with events lost in reassembly has `rx_discards_phy` > 0; `rx_out_of_buffer`, `Udp.RcvbufErrors` and `Ip.InDiscards` are 0 in all 72 runs. The worst runs are single bursts: 1 MiB at MTU 6000 / 0.91 Mpps run 2 (1,868 events, 21,882 discards), MTU 7500 run 3 (854 events, 11,534 discards).
- **Whole events never seen** in four runs (1 MiB: MTU 4500 / 0.91 Mpps run 2, 309; MTU 6000 / 10 Gbps run 2, 90. 171 KiB: MTU 9000 / 10 Gbps run 2, 549; MTU 9000 / 0.91 Mpps run 3, 3,114). In each, `e2sar_nicmon.sh` shows one or a few seconds where 3k–68k packets reached the NIC and not UDP, with no drop counter (the "kernel IP→UDP drop" class of the [loss attribution](2026-12-05-loss-by-cause-all-runs.md)).
- **DAOS:** 0 enqueue loss and 0 failed writes in every run.

**Reading it**

1. **The packet rate is not what loses events.** MTU 1500 at 0.87–0.91 Mpps is lossless in all 12 of its runs; MTU 9000 at 0.14 Mpps loses in 4 of 6.
2. **Packet size and train length are.** Above MTU 1500 the loss is the start-of-run and burst NIC port discards seen at MTU 9000 throughout the [ladder](2026-12-05-receiver-capacity-ladder.md#3-r2r4-e2sar-daos-lb). An event's packets go out back to back from one sender thread; a 1 MiB event is 118 packets of 8,936 B at MTU 9000, a 171 KiB event 20. The longer, heavier trains overrun the NIC port buffer more often: 1 MiB events lose from MTU 3000–4500, 171 KiB events from 4500 at 0.91 Mpps and only at 9000 at 10 Gbps.
3. **For the end-to-end path:** with 171 KiB frames, raising the return-path MTU from 1500 to 3000 doubles the data rate at the same 0.91 Mpps (10.4 → 20.9 Gbps per node) with no loss in these runs. Above that, expect ~2–5×10⁻⁵ of the frames to be lost to NIC port discards, with occasional runs near 10⁻³.

## 3. To do

- [ ] Repeat 171 KiB at MTU 3000 and 4500, 0.91 Mpps, with more runs (say 10), to place the lossless limit between them.
- [ ] Look at the per-event timing CSVs of the 1 MiB runs for when the discards happen (start of run vs bursts).
- [ ] Larger NIC receive rings or flow control on ebpf2201 (`ethtool -G`, `-A`) against the port discards.

## 4. Full table

From `scripts/submission-plots/ladder_table.py`, also kept as [`data/mtu_sweep/summary.csv`](../../scripts/submission-plots/data/mtu_sweep/summary.csv) (median over 3 runs; *Mpps* = ingest Gbps / (MTU − 64 B) / 8; *Whole events missing* = lost − send errors − lost in reassembly).

| Step | MTU | Event | Target Gbps | Ingest Gbps | Mpps | Lossless | Median loss | Max loss | rx_discards_phy | rx_out_of_buffer | Lost in reassembly | Whole events missing | Send errors |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lb | 1500 | 1 MiB | 10 | 9.99 | 0.87 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| lb | 1500 | 1 MiB | 10.454 | 10.43 | 0.91 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| lb | 3000 | 1 MiB | 10 | 9.98 | 0.43 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| lb | 3000 | 1 MiB | 21.374 | 21.29 | 0.91 | 1/3 | 3.9e-05 | 4.6e-05 | 64 | 0 | 13 | 0 | 0 |
| lb | 4500 | 1 MiB | 10 | 9.98 | 0.28 | 0/3 | 4.2e-05 | 1.1e-04 | 35 | 0 | 13 | 0 | 0 |
| lb | 4500 | 1 MiB | 32.294 | 32.15 | 0.91 | 1/3 | 2.2e-05 | 1.5e-03 | 272 | 0 | 32 | 309 | 0 |
| lb | 6000 | 1 MiB | 10 | 9.99 | 0.21 | 0/3 | 7.0e-05 | 1.4e-03 | 30 | 0 | 16 | 90 | 0 |
| lb | 6000 | 1 MiB | 43.214 | 42.85 | 0.90 | 0/3 | 1.1e-04 | 6.0e-03 | 22,532 | 0 | 1,916 | 0 | 0 |
| lb | 7500 | 1 MiB | 10 | 9.99 | 0.17 | 0/3 | 7.0e-05 | 8.4e-05 | 79 | 0 | 14 | 0 | 0 |
| lb | 7500 | 1 MiB | 54.134 | 53.85 | 0.91 | 0/3 | 1.4e-04 | 2.2e-03 | 13,012 | 0 | 954 | 0 | 0 |
| lb | 9000 | 1 MiB | 10 | 9.99 | 0.14 | 1/3 | 5.6e-05 | 7.0e-05 | 44 | 0 | 11 | 0 | 86 |
| lb | 9000 | 1 MiB | 65.054 | 64.62 | 0.90 | 0/3 | 5.6e-05 | 6.9e-05 | 1,298 | 0 | 83 | 0 | 0 |
| lb | 1500 | 171 KiB | 10 | 9.86 | 0.86 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| lb | 1500 | 171 KiB | 10.454 | 10.37 | 0.90 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| lb | 3000 | 171 KiB | 10 | 9.84 | 0.42 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| lb | 3000 | 171 KiB | 21.374 | 20.88 | 0.89 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| lb | 4500 | 171 KiB | 10 | 9.85 | 0.28 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| lb | 4500 | 171 KiB | 32.294 | 31.30 | 0.88 | 0/3 | 4.8e-05 | 1.5e-04 | 2,541 | 0 | 308 | 0 | 0 |
| lb | 6000 | 171 KiB | 10 | 9.84 | 0.21 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| lb | 6000 | 171 KiB | 43.214 | 41.46 | 0.87 | 0/3 | 2.5e-05 | 3.8e-05 | 1,382 | 0 | 161 | 0 | 0 |
| lb | 7500 | 171 KiB | 10 | 9.84 | 0.17 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| lb | 7500 | 171 KiB | 54.134 | 52.30 | 0.88 | 0/3 | 3.2e-05 | 5.3e-05 | 2,182 | 0 | 234 | 2 | 0 |
| lb | 9000 | 171 KiB | 10 | 9.85 | 0.14 | 1/3 | 4.7e-06 | 1.3e-03 | 12 | 0 | 5 | 549 | 0 |
| lb | 9000 | 171 KiB | 65.054 | 61.49 | 0.86 | 0/3 | 2.3e-05 | 1.1e-03 | 1,986 | 0 | 181 | 3,117 | 3 |

## 5. Reproducing

```bash
# on the nodes, after (or instead of) the ladder's R4 step: both sides, same order
setsid bash ladder_mtu_sweep.sh recv > ~/e2sar_run/ladder_mtu_sweep_recv.out 2>&1 < /dev/null &   # ebpf2201
setsid bash ladder_mtu_sweep.sh send > ~/e2sar_run/ladder_mtu_sweep_send.out 2>&1 < /dev/null &   # ebpf2203
# laptop: send errors, tables, figure (mtu_sweep_plot.py wants pps_1MiB.csv, pps_171KiB.csv, gbps_1MiB.csv, gbps_171KiB.csv)
for s in pps gbps; do for f in 1MiB 171KiB; do
  ladder_send_errors.sh ~/e2sar_run/ladder_mtu_${s}_${f}/lb/results.csv > sweep/${s}_${f}.csv; done; done
scripts/submission-plots/ladder_table.py sweep/*.csv
scripts/submission-plots/mtu_sweep_plot.py mtu_sweep.png sweep
```

`SWEEP_MPPS`, `SWEEP_GBPS`, `MTUS` and `SWEEP_SIZE` in `ladder_grid.sh` set the grid. The four tables, with `send_errors`, are kept in `scripts/submission-plots/data/mtu_sweep/`, so `mtu_sweep_plot.py out.png scripts/submission-plots/data/mtu_sweep` redraws the figure without the nodes.
