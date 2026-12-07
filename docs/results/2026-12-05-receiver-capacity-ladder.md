---
type: Result
title: "Receiver-capacity ladder on one DAOS worker node: paced iperf3, E2SAR reassembly, DAOS writes, through the LB (2026-12-05)"
description: "ebpf2203 -> ebpf2201, one direction, each step adding one part of the return path: R1 16 paced iperf3 UDP streams (110 runs), R2 e2sar_daos_recv --dryrun, R3 with DAOS writes into sc-demo, R4 the same through LB 705 (36 runs each: 1 MiB events at MTU 9000, 10-60 Gbps; 171 KiB events at MTU 1500, 2.5-15 Gbps; 60 s, 3 runs per rate). Baseline for CCGrid27 Sec. IV-B (Worker Node Ingest Baseline), replacing the unpaced iperf3 table. MTU 1500: iperf3 lossless up to 1.6 Mpps (18.8 Gbps); E2SAR median loss 0 up to 1.09 Mpps (12.5 Gbps) at every step (R3 and R4 also at 1.30 Mpps) and all 9 runs at 1.09 Mpps lossless, above the 0.91 Mpps per node of the LB 686 20.9 Gbps run, but 3 of the 45 runs at 0.22-0.87 Mpps lost 11-431 events, each for a different reason; one R2 run at 1.30 Mpps lost 0.72% to NIC ring overflow (rx_out_of_buffer). MTU 9000: iperf3 loses from 0.3 Mpps (21.5 Gbps); E2SAR loses at almost every rate in every step (median 2e-5 to 4e-3), all NIC port discards, mostly in a run's first seconds. DAOS writes (R3) add no loss; the LB (R4) adds ~3 s before the first event and 0.5-2% less ingest, and at 20 Gbps lost through every run. Sender sendmsg EPERM errors (5 runs) are taken out of the loss. New scripts in scripts/submission-plots/."
tags: [ebpf-testbed, e2sar_daos_recv, e2sar_perf, iperf3, lb, ejfat, sc-demo, node-to-node, receiver-capacity, packet-rate, loss, rx_discards_phy, nic, mtu, rate-sweep, baseline, ccgrid27, todo]
sources:
  - { id: scripts, resource: "../../scripts/submission-plots/", title: "ladder_*.sh, iperf3_paced_*.sh, ladder_bars.py, iperf3_baseline_plot.py, ladder_table.py" }
  - { id: iperf3, resource: "2026-12-04-iperf3-udp-three-facilities.md", title: "Unpaced iperf3 UDP at the three facilities" }
  - { id: sweep, resource: "2026-12-05-mtu-sweep-via-lb.md", title: "R4 MTU sweep" }
  - { id: e2e, resource: "2026-11-12-045334UTC-lb686-two-workers-10tb.md", title: "LB 686, 20.9 Gbps, 0.91 Mpps per node" }
  - { id: tuning, resource: "2026-10-29-receiver-tuning.md", title: "Receiver tuning" }
---

# Receiver-capacity ladder on one DAOS worker node (2026-12-05)

**Objective.** Find how many packets per second one DAOS worker node at the ebpf testbed (Facility A) takes in without loss, and which part of the return path costs what. Each step adds one component:

| Step | What runs on the receiver (ebpf2201) | Sender (ebpf2203) |
|---|---|---|
| **R1** | iperf3 UDP server | 16 **paced** iperf3 UDP streams |
| **R2** | `e2sar_daos_recv --dryrun` (reassemble, then discard; no DAOS) | 16 `e2sar_perf`, one per receive port |
| **R3** | `e2sar_daos_recv` writing to DAOS (pool `sc-demo`) | as R2 |
| **R4** | as R3, registered with the LB (`--withcp`) | one `e2sar_perf --sockets 16` through the LB, A → B → A |

It is the baseline of the CCGrid27 paper's Sec. IV-B *Worker Node Ingest Baseline* (`secs/eval-e2e.tex`, Figs. `fig:iperf3-baseline` and `fig:receiver-ladder`). It replaces the unpaced iperf3 numbers ([three facilities](2026-12-04-iperf3-udp-three-facilities.md)), which measure the slower of sender and receiver, with paced senders and the receivers of the IV-C runs.

**Short answer.**

- **MTU 1500 (171 KiB events):** E2SAR's median loss is 0 up to **1.09 Mpps (12.5 Gbps)** with or without DAOS, with or without the LB (with DAOS also at 1.30 Mpps), and all 9 runs at **1.09 Mpps (12.5 Gbps)** were lossless. That is above the **0.91 Mpps per node** of the [LB 686 20.9 Gbps run](2026-11-12-045334UTC-lb686-two-workers-10tb.md). Not every run below that was lossless: 3 of the 45 runs at 0.22–0.87 Mpps lost 11, 431 and 50 events, each for a different reason (§3). iperf3 is lossless to 1.6 Mpps, so E2SAR's ceiling is ~1.1–1.3 Mpps. At 1.30 Mpps one R2 run lost 0.72%, all to NIC ring overflow (`rx_out_of_buffer`).
- **MTU 9000 (1 MiB events):** loss at nearly every rate in every step, median 2×10⁻⁵–4×10⁻³, from 10 Gbps (0.14 Mpps) up. All of it is NIC port discards (`rx_discards_phy`), and most of it falls in the first seconds of a run. Paced iperf3 also loses from 0.3 Mpps at this MTU. So at MTU 9000 the loss comes from line-rate bursts of jumbo frames at the NIC, not from the packet rate.
- **DAOS adds no loss** (R3 vs R2). **The LB** (R4 vs R3) adds ~3.3 s before the first event and 0.5–2% lower ingest (a longer window, not loss). At 20 Gbps all three R4 runs lost (2.4×10⁻³) through the whole run.

## 1. Setup

| | |
|---|---|
| Nodes | sender ebpf2203 (129.57.178.86), receiver ebpf2201 (129.57.178.85), `enp1s0f1np1`, 100 Gb/s, interface MTU 9000, same subnet |
| When (UTC, 2026-12-05) | R1 11:47–12:29, R2 12:42–13:29, R3 14:58–15:49, R4 18:48–19:43 |
| Build | `~/daq/e2sar-daos` at 051e91d, E2SAR from `~/opt/e2sar` |
| LB | **LB 705** (R4 only; freed 2026-12-05 ~23:15 UTC for LB 706, see the private `~/e2sar_instance.env`) |
| DAOS | pool `sc-demo`; one container `ladder-<tag>` per run, destroyed after it; a pool guard stops a run below 0.8 TB free |
| Receiver | `-b 1073741824 --threads 16 --chunk 1024 --timing-csv`; 1 MiB: `--timeout 10000 --deq 32 --inflight 256`; 171 KiB: `--timeout 500 --deq 16 --inflight 128` |
| Sender | `e2sar_perf -s --mtu M -l SIZE --rate R -b 1073741824`. Node to node: 16 processes, process *k* to port 20600+*k* at R/16 with `--dataid 4321+k` (without an LB `e2sar_perf` sends everything to one port, and one receive thread takes ~0.2 Mpps). R4: one process with `--sockets 16`; the LB spreads events over the 16 ports |
| Grid (R2–R4) | 1 MiB at MTU 9000: 10, 20, 30, 40, 50, 60 Gbps; 171 KiB (175,104 B) at MTU 1500: 2.5, 5, 7.5, 10, 12.5, 15 Gbps; 60 s of sending per run, 3 runs per rate, 36 runs per step |
| R1 | iperf3 3.19, 16 streams, `-b` per stream, datagram MTU−28, 20 s per run, 5 runs per rate; 1472 B at 0.2–1.6 Mpps, 8972 B at 0.1–1.2 Mpps (110 runs) |
| Counters | `scripts/e2sar_nicmon.sh` (1 s samples of NIC, IP, UDP counters) around every run |

The 1 MiB / MTU 9000 events match the synthetic return-path runs ([Perlmutter](2026-10-27-perlmutter-rate-sweep.md), [LUX](2026-11-24-perlmutter-vs-lux-upper-bound.md)); 171 KiB / MTU 1500 matches the [LB 686 end-to-end run](2026-11-12-045334UTC-lb686-two-workers-10tb.md).

**Loss.** For R2–R4, *lost* = events sent − events committed (reassembled, for `--dryrun`). Five runs had `sendmsg` errors on the sender (`EPERM`, "Operation not permitted"; `e2sar_perf` reports "N packets sent, E errors"); each lost one event that never left ebpf2203, so these are taken out: loss = (lost − send errors) / (sent − send errors). For R1, loss = iperf3 lost / sent datagrams, and the 10 of 110 runs whose sender reached less than 90% of the target rate (sender stalls) are left out.

## 2. R1: paced iperf3

![Packet loss rate against received packet rate, MTU 9000 left (lossless to 0.2 Mpps, then 3e-4 to 2e-3 from 0.4 Mpps, 86 Gbps at 1.2 Mpps), MTU 1500 right (0 at every rate up to 1.6 Mpps, 19 Gbps)](../images/2026-12-05-iperf3-paced-baseline.png)

| MTU | Mpps | Gbps | Lossless | Median loss | Max loss | `rx_discards_phy` | Receiver CPU |
|---|---|---|---|---|---|---|---|
| 1500 | 0.2–1.6 (11 rates) | 2.4–18.8 | **all 50 kept runs** | 0 | 0 | 0 | 72–371% |
| 9000 | 0.1 | 7.2 | 5/5 | 0 | 0 | 0 | 35% |
| 9000 | 0.2 | 14.4 | 5/5 | 0 | 0 | 0 | 85% |
| 9000 | 0.3 | 21.5 | 2/4 | 5.8×10⁻⁷ | 1.7×10⁻⁶ | 17 | 132% |
| 9000 | 0.4 | 28.7 | 0/4 | 3.1×10⁻⁴ | 3.9×10⁻⁴ | 10,185 | 164% |
| 9000 | 0.6 | 43.0 | 0/4 | 1.4×10⁻³ | 1.5×10⁻³ | 65,197 | 181% |
| 9000 | 0.8 | 57.3 | 0/5 | 1.8×10⁻³ | 2.0×10⁻³ | 130,373 | 233% |
| 9000 | 1.0 | 71.6 | 0/5 | 1.9×10⁻³ | 9.8×10⁻² | 237,910 | 313% |
| 9000 | 1.2 | 86.1 | 0/5 | 7.3×10⁻⁴ | 1.8×10⁻³ | 117,864 | 353% |

(0.5, 0.7 and 0.9 Mpps at MTU 9000 follow the same trend; every rate is in `per_run.csv`.) `rx_out_of_buffer` and `Udp.RcvbufErrors` stayed 0 in every run: with 16 paced streams the socket buffer that overflowed in the [unpaced runs](2026-12-04-iperf3-udp-three-facilities.md) is never the problem. At MTU 9000 every lost datagram is a NIC port discard.

## 3. R2–R4: E2SAR, DAOS, LB

![Grouped bars of event loss rate per rate, three shades per group (reassemble only, + DAOS write, + DAOS write via LB). MTU 9000 top: loss 1e-5 to 1e-2 at every rate in every step; dotted lines at the per-node rates of the Perlmutter and LUX runs. MTU 1500 bottom: medians 0 everywhere except R2 at 15 Gbps; whiskers to 1e-3 from single runs; dotted line E2E at 0.91 Mpps](../images/2026-12-05-receiver-ladder.png)

Medians over 3 runs; the full per-rate table is in §6.

| MTU / event | Gbps (Mpps) | R2 reassemble only | R3 + DAOS | R4 + DAOS via LB |
|---|---|---|---|---|
| 9000 / 1 MiB | 10 (0.14) | 3.7×10⁻³ (0/3) | 2.3×10⁻³ (0/3) | 1.4×10⁻⁴ (0/3) |
| | 20 (0.28) | 4.2×10⁻⁵ (1/3) | 2.1×10⁻⁵ (1/3) | 2.4×10⁻³ (0/3) |
| | 30 (0.42) | 8.9×10⁻⁴ (0/3) | 7.5×10⁻⁴ (1/3) | 1.2×10⁻⁴ (1/3) |
| | 40 (0.56) | 4.2×10⁻⁴ (0/3) | 3.1×10⁻⁴ (0/3) | 5.2×10⁻⁵ (0/3) |
| | 50 (0.70) | 7.9×10⁻⁴ (0/3) | 4.5×10⁻⁵ (0/3) | 1.8×10⁻⁴ (0/3) |
| | 60 (0.84) | 4.7×10⁻⁵ (0/3), max 1.8×10⁻² | 8.4×10⁻⁵ (0/3) | 6.1×10⁻⁴ (0/3) |
| 1500 / 171 KiB | 2.5–7.5 (0.22–0.65) | 0 (9/9) | 0 (8/9) | 0 (8/9) |
| | 10 (0.87) | 0 (2/3) | 0 (3/3) | 0 (3/3) |
| | 12.5 (1.09) | 0 (3/3) | 0 (3/3) | 0 (3/3) |
| | 15 (1.30) | 3.7×10⁻⁵ (1/3), max 7.2×10⁻³ | 0 (3/3) | 0 (3/3) |

(lossless runs in brackets)

**Where the events were lost** (counters over the run, matched with the 1 s samples):

- **MTU 9000: NIC port discards.** Every lossy 1 MiB run has `rx_discards_phy` > 0, and `rx_out_of_buffer`, `Udp.RcvbufErrors` and `Ip.InDiscards` are 0 in all of them. In most runs the discards stop within 2–25 s of the start. The exceptions run to the end: R2 60 Gbps run 1 (144k discards, 51k after 40 s; lost 1.8%), R4 at 20 Gbps (all 3 runs, 1.8–2.2k discards each, 24–42% of them after 40 s), R4 50 Gbps run 3. The losses are not monotonic in rate: R2 and R3 lose most at 10 Gbps, the lowest rate.
- **MTU 1500: lossless except four runs.**
  - R2 15 Gbps run 1: 201,467 `rx_out_of_buffer` (NIC ring full) in 12:55:32–37, and ~35k packets/s that the NIC counted but UDP never saw. 4,207 events lost in reassembly, 427 never seen.
  - R2 10 Gbps run 3: 11 events, 50 `rx_discards_phy`.
  - R3 7.5 Gbps run 2: 431 events (1.3×10⁻³), 424 of them never seen at all; no drop counter moved, but in two seconds 52,238 and 6,434 packets reached the NIC and not UDP (the "kernel IP→UDP drop" class of the [loss attribution](2026-12-05-loss-by-cause-all-runs.md)).
  - R4 2.5 Gbps run 1: 50 events never seen, no counter on ebpf2201 (lost before it: LB or WAN).
- **Send errors** (not counted as loss): R2 15 Gbps run 2 (823), R3 10 Gbps run 1 (638), R3 60 Gbps run 3 (622), R4 40 Gbps run 2 (347), R4 15 Gbps run 3 (801).
- **DAOS:** 0 enqueue loss and 0 failed writes in all 72 DAOS runs.

**R3 vs R2** (DAOS writes): first event within ±0.17 s, ingest within 0.7%, loss no higher. **R4 vs R3** (the LB): the first event arrives ~3.3 s later and the ingest rate is 0.5–2% lower, from the longer window, not from loss. (Paper figures `res-ladder-r2-vs-r3-interim.pdf` and `res-ladder-r3-vs-r4.pdf`, from `ladder_gbps_ratio.py`.)

## 4. What this means

1. At MTU 1500 a worker node has headroom over the end-to-end run: 0.91 Mpps per node there; here every run at 1.09 Mpps was lossless in every step, and 42 of the 45 runs at lower rates (the other 3 lost 11–431 events). A single E2SAR receive thread takes ~0.2 Mpps, so spreading events over 16 ports (the LB's job) is required.
2. At MTU 9000 loss doesn't need a high packet rate: 0.14 Mpps loses as much as 0.84 Mpps. Bursts of jumbo frames at line rate overrun the NIC port buffer, mostly while a run starts. Pacing alone doesn't fix it: `e2sar_perf --rate` paces events, and the frames of one event go out back to back ([sender analysis](2026-10-19-bottleneck-e2sar-ft.md#sender-one-event-is-sent-by-one-thread)). The [MTU sweep](2026-12-05-mtu-sweep-via-lb.md) looks at where between 1500 and 9000 this starts.
3. DAOS is not a source of loss at these rates (up to 60 Gbps per node).

## 5. To do

- [ ] R4 at 20 Gbps lost in all three runs through the whole run, unlike its neighbours: rerun to see whether it repeats on LB 706.
- [ ] R2 and R3 lose most at 10 Gbps: check the timing CSVs for the per-event arrival burstiness at 10 vs 20 Gbps.
- [ ] The 0.13% R3 run at MTU 1500 (no drop counter): repeat with `e2sar_nicmon.sh` also sampling `/proc/net/softnet_stat` per CPU.
- [ ] The sender's `EPERM` from `sendmsg` (5 runs here, 2 in the [MTU sweep](2026-12-05-mtu-sweep-via-lb.md)): not explained; likely a local firewall/conntrack or the qdisc on ebpf2203.

## 6. Full table

From `scripts/submission-plots/ladder_table.py`, also kept as [`data/ladder/summary.csv`](../../scripts/submission-plots/data/ladder/summary.csv) (median over 3 runs; *Mpps* = ingest Gbps / (MTU − 64 B) / 8; *Whole events missing* = lost − send errors − lost in reassembly: no fragment of the event was reassembled).

| Step | MTU | Event | Target Gbps | Ingest Gbps | Mpps | Lossless | Median loss | Max loss | rx_discards_phy | rx_out_of_buffer | Lost in reassembly | Whole events missing | Send errors |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dryrun | 9000 | 1 MiB | 10 | 9.96 | 0.14 | 0/3 | 3.7e-03 | 6.4e-03 | 10,216 | 0 | 858 | 84 | 0 |
| dryrun | 9000 | 1 MiB | 20 | 20.00 | 0.28 | 1/3 | 4.2e-05 | 6.1e-04 | 596 | 0 | 93 | 0 | 0 |
| dryrun | 9000 | 1 MiB | 30 | 29.97 | 0.42 | 0/3 | 8.9e-04 | 2.2e-03 | 7,815 | 0 | 802 | 0 | 0 |
| dryrun | 9000 | 1 MiB | 40 | 39.97 | 0.56 | 0/3 | 4.2e-04 | 5.1e-03 | 19,065 | 0 | 1,581 | 0 | 0 |
| dryrun | 9000 | 1 MiB | 50 | 49.93 | 0.70 | 0/3 | 7.9e-04 | 1.8e-03 | 17,168 | 0 | 1,098 | 0 | 0 |
| dryrun | 9000 | 1 MiB | 60 | 59.96 | 0.84 | 0/3 | 4.7e-05 | 1.8e-02 | 144,517 | 0 | 7,642 | 0 | 0 |
| dryrun | 1500 | 171 KiB | 2.5 | 2.50 | 0.22 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| dryrun | 1500 | 171 KiB | 5 | 5.00 | 0.44 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| dryrun | 1500 | 171 KiB | 7.5 | 7.50 | 0.65 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| dryrun | 1500 | 171 KiB | 10 | 9.99 | 0.87 | 2/3 | 0 | 2.6e-05 | 50 | 0 | 11 | 0 | 0 |
| dryrun | 1500 | 171 KiB | 12.5 | 12.48 | 1.09 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| dryrun | 1500 | 171 KiB | 15 | 14.96 | 1.30 | 1/3 | 3.7e-05 | 7.2e-03 | 252 | 201,467 | 4,236 | 427 | 823 |
| daos | 9000 | 1 MiB | 10 | 9.98 | 0.14 | 0/3 | 2.3e-03 | 3.0e-03 | 3,736 | 0 | 362 | 96 | 0 |
| daos | 9000 | 1 MiB | 20 | 20.00 | 0.28 | 1/3 | 2.1e-05 | 4.1e-04 | 396 | 0 | 62 | 0 | 0 |
| daos | 9000 | 1 MiB | 30 | 29.97 | 0.42 | 1/3 | 7.5e-04 | 1.1e-03 | 4,131 | 0 | 389 | 0 | 0 |
| daos | 9000 | 1 MiB | 40 | 39.97 | 0.56 | 0/3 | 3.1e-04 | 4.4e-04 | 3,237 | 0 | 225 | 0 | 0 |
| daos | 9000 | 1 MiB | 50 | 49.97 | 0.70 | 0/3 | 4.5e-05 | 6.2e-05 | 612 | 0 | 51 | 0 | 0 |
| daos | 9000 | 1 MiB | 60 | 59.97 | 0.84 | 0/3 | 8.4e-05 | 1.4e-04 | 1,798 | 0 | 135 | 0 | 622 |
| daos | 1500 | 171 KiB | 2.5 | 2.50 | 0.22 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| daos | 1500 | 171 KiB | 5 | 5.00 | 0.44 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| daos | 1500 | 171 KiB | 7.5 | 7.50 | 0.65 | 2/3 | 0 | 1.3e-03 | 0 | 0 | 7 | 424 | 0 |
| daos | 1500 | 171 KiB | 10 | 9.99 | 0.87 | 3/3 | 0 | 0 | 0 | 0 | 4 | 0 | 638 |
| daos | 1500 | 171 KiB | 12.5 | 12.48 | 1.09 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| daos | 1500 | 171 KiB | 15 | 14.97 | 1.30 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| lb | 9000 | 1 MiB | 10 | 9.98 | 0.14 | 0/3 | 1.4e-04 | 2.1e-04 | 137 | 0 | 33 | 0 | 0 |
| lb | 9000 | 1 MiB | 20 | 19.88 | 0.28 | 0/3 | 2.4e-03 | 2.5e-03 | 6,132 | 0 | 974 | 0 | 0 |
| lb | 9000 | 1 MiB | 30 | 29.83 | 0.42 | 1/3 | 1.2e-04 | 4.9e-04 | 1,272 | 0 | 130 | 0 | 0 |
| lb | 9000 | 1 MiB | 40 | 39.77 | 0.56 | 0/3 | 5.2e-05 | 8.7e-05 | 461 | 0 | 48 | 0 | 347 |
| lb | 9000 | 1 MiB | 50 | 49.66 | 0.69 | 0/3 | 1.8e-04 | 4.5e-03 | 19,243 | 0 | 1,697 | 0 | 0 |
| lb | 9000 | 1 MiB | 60 | 59.48 | 0.83 | 0/3 | 6.1e-04 | 3.3e-03 | 26,662 | 0 | 1,708 | 0 | 0 |
| lb | 1500 | 171 KiB | 2.5 | 2.49 | 0.22 | 2/3 | 0 | 4.7e-04 | 0 | 0 | 0 | 50 | 0 |
| lb | 1500 | 171 KiB | 5 | 4.97 | 0.43 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| lb | 1500 | 171 KiB | 7.5 | 7.45 | 0.65 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| lb | 1500 | 171 KiB | 10 | 9.84 | 0.86 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| lb | 1500 | 171 KiB | 12.5 | 12.27 | 1.07 | 3/3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| lb | 1500 | 171 KiB | 15 | 14.71 | 1.28 | 3/3 | 0 | 0 | 0 | 0 | 7 | 0 | 801 |

## 7. Data and reproducing

On the shared `$HOME` of the ebpf nodes: `~/e2sar_run/ladder/{dryrun,daos,lb}/` (`results.csv`, and per run `recv.log`, `send*.log`, `timing.csv`, `nic_*.txt`, `nic_report.txt`); R1 in `~/daq/iperf3-paced-20261205/results/` (`paced_mtu*_M*_r*.json`, `runs.csv`, `counters.csv`, `per_run.csv`). The DAOS containers were destroyed after each run. Copies of the result tables, with the `send_errors` column, are in the repo: `scripts/submission-plots/data/ladder/{dryrun,daos,lb}.csv` and `data/iperf3_paced_per_run.csv`; `ladder_table.py data/ladder/*.csv` prints §6.

```bash
# on the nodes (scripts copied to ~/daq/ladder-20261205/); start both sides, they meet through files
setsid bash ladder_recv.sh dryrun > ~/e2sar_run/ladder_r2_recv.out 2>&1 < /dev/null &   # ebpf2201
setsid bash ladder_send.sh dryrun > ~/e2sar_run/ladder_r2_send.out 2>&1 < /dev/null &   # ebpf2203 (or ladder_launch.sh)
# then daos and lb; R1: iperf3_paced_server.sh DIR (ebpf2201), iperf3_paced_client.sh DIR (ebpf2203)

# tables and figures (laptop; matplotlib)
for s in dryrun daos lb; do ladder_send_errors.sh ~/e2sar_run/ladder/$s/results.csv > $s.csv; done
scripts/submission-plots/ladder_table.py dryrun.csv daos.csv lb.csv
scripts/submission-plots/ladder_bars.py ladder.png dryrun.csv daos.csv lb.csv
scripts/submission-plots/iperf3_paced_analyze.py ~/daq/iperf3-paced-20261205/results   # -> per_run.csv
scripts/submission-plots/iperf3_baseline_plot.py r1.png per_run.csv
```

Launch detached (`setsid`, or `ladder_launch.sh`): a plain `nohup` inside `ssh` hangs. On NFS a file the other node just made can stay invisible for 40–50 s; the scripts `ls -a` the directory first.
