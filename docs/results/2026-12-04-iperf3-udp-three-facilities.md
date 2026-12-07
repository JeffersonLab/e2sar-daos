---
type: Result
title: "iperf3 UDP node to node at the ebpf testbed, Perlmutter and LUX: sender rate, goodput and loss (2026-12-04/05)"
description: "Unpaced (-b 0) iperf3 UDP between two nodes inside each facility, 4 and 8 streams, datagrams of 1472 and 8972 B, volumes 1-100 GiB fitted to t = t0 + V/r, 10 runs per case, as the intra-facility baseline for the CCGrid27 Network Characterization (Table iperf3-udp). LUX (C_far): the sender is the limit, ~0.75-0.78 Mpps with 4 streams (8.8 / 55.9 Gbps) and fewer with 8 (0.47-0.48 Mpps), with almost no loss. ebpf testbed (A): same 4-stream rate (9.6 / 56.5 Gbps), 8 streams reach 1.4 Mpps (16.8 / 94.7 Gbps), but only MTU 1500 with 4 streams is lossless; the rest overflow the receive socket buffer. Perlmutter (C_near): the sender sends as much as at A (up to 104 Gbps) but the receiver delivers only 41-79% of it (8.1-42.7 Gbps), no run lossless, most drops below the socket. Unpaced goodput is an upper bound, not a lossless rate; the paced runs in 2026-12-05-receiver-capacity-ladder.md give the lossless packet rate of an ebpf receiver."
tags: [iperf3, ebpf-testbed, perlmutter, nersc, lux, olcf, lcf, node-to-node, network, throughput, packet-rate, loss, mtu, sockets, parallelism, baseline, ccgrid27]
sources:
  - { id: repo, resource: "https://github.com/xinxin-mei/lux-network-tests", title: "lux-network-tests (laptop: ~/Documents/DAQ/lcf-network-tests), commits 6a3d02b..53a9a8d" }
  - { id: lux, resource: "https://github.com/xinxin-mei/lux-network-tests/blob/main/lux/lux-results.md", title: "lux/lux-results.md" }
  - { id: ebpf, resource: "https://github.com/xinxin-mei/lux-network-tests/blob/main/ebpf/ebpf-results.md", title: "ebpf/ebpf-results.md" }
  - { id: pm, resource: "https://github.com/xinxin-mei/lux-network-tests/blob/main/perlmutter/perlmutter-results.md", title: "perlmutter/perlmutter-results.md" }
  - { id: csv, resource: "../../scripts/submission-plots/data/iperf3_udp_three_facilities.csv", title: "The results table as CSV" }
  - { id: ladder, resource: "2026-12-05-receiver-capacity-ladder.md", title: "Receiver-capacity ladder on the ebpf testbed" }
---

# iperf3 UDP node to node at the ebpf testbed, Perlmutter and LUX (2026-12-04/05)

**Objective.** Measure, at each facility of the streaming paths, what two of its own nodes exchange over UDP with no LB, no E2SAR and no DAOS: the sender's packet rate, the delivered rate (goodput) and the loss, at MTU 1500 and 9000 with 4 and 8 streams. This is the intra-facility baseline of the CCGrid27 paper's *Network Characterization* (`secs/eval-network.tex`, Table `tab:iperf3-udp`; the section is out of the PDF for now). The paper names the sites Facility A (ebpf testbed), C_near (Perlmutter) and C_far (LUX).

**Short answer.** With unpaced senders the three facilities differ in *who* is the limit:

- **LUX (C_far):** the sender. 4 streams send ~0.75–0.78 Mpps, 8 streams fewer (0.47–0.48 Mpps); the receiver keeps up and nearly nothing is lost.
- **ebpf testbed (A):** the same 4-stream rate as LUX; 8 streams reach ~1.4 Mpps (94.7 Gbps at 8972 B). Only 1472 B × 4 streams is lossless in every run; everything else overflows the receive socket buffer.
- **Perlmutter (C_near):** the receiver. The sender is as fast as at A (up to 104 Gbps) but only 41–79% is delivered, and no run is lossless.

So an unpaced goodput is an upper bound, not the rate a node takes without loss. The [receiver-capacity ladder](2026-12-05-receiver-capacity-ladder.md) measures that rate on an ebpf receiver with paced senders.

The full write-ups, raw iperf3 JSON, Slurm logs and plot scripts are in the separate (private) repo [lux-network-tests](https://github.com/xinxin-mei/lux-network-tests); this page collects the numbers and links to them.

## 1. Setup

| | ebpf testbed (A) | Perlmutter (C_near) | LUX (C_far) |
|---|---|---|---|
| Nodes (sender → receiver) | ebpf2203 → ebpf2201 | one node pair per case (Slurm `debug`) | lux013 → lux014 (P=4), lux113 → lux114 (P=8) |
| Interface | `enp1s0f1np1`, 100 Gb/s, MTU 9000 | `hsn0` Slingshot, 200 Gb/s, MTU 9000 | `frontend`, 400 Gb/s |
| Node-to-node RTT | 0.42 ms | 0.12–0.14 ms | 0.43 ms |
| iperf3 | 3.19 (`/nvme/baldin/iperf3-alma-9.6`) | 3.22.1 | 3.22.1 |
| Socket buffer | kernel default 1 GiB (no `-w`) | `-w 256M` | `-w 256M` |
| When (UTC) | 2026-12-05 03:28–04:25 (volumes), 10 s runs `tput-20261205` | 2026-12-05 05:06–06:30 | 2026-12-04 21:18 – 2026-12-05 ~05:00 |
| Jobs / result dirs | `ebpf/results/ebpf-20261204`, `tput-20261205` | 62663011, 62663013, 62663014+62666639, 62663016 | 460939 (P=4), 461412 (P=8); 461122 (512 MiB buffer); 460913, 460975 (TCP) |

Common to all: `iperf3 -u -b 0 -l <MTU−28> -P {4,8}`, datagram payload 1472 B ("MTU 1500") or 8972 B ("MTU 9000"); volumes `-n` 1, 10, 50, 100 GiB plus 10 s runs (`-t 10`, 2 s omitted); 11 reps per case, rep 0 (cold) dropped; iperf3 not pinned to a NUMA node. Script: `iperf3-bench/iperf3-slurm.sh` (Slurm sites) and `ebpf/iperf3-ebpf-client.sh`.

**How the rates are defined** (`iperf3-bench/table.py`, `plot_send_goodput.py`):

- **Sender rate:** median `end.sum_sent` Gbps of the ten 10 s runs: what the client handed to its sockets, delivered or not.
- **Goodput:** `r` of a least-squares fit of `t = t0 + V/r` (Hockney's α–β model) to the per-volume medians at 10, 50 and 100 GiB, with `V` the *received* data. The 1 GiB points are left out: iperf3 ends a `-n` test only on its 0.1 s report tick.
- **Packet rate:** goodput / datagram payload. Note that iperf3's `sum_received.packets` counts lost datagrams too, so `packets/seconds` is the *sent* packet rate.

## 2. Results

![Bars per facility and (MTU, P): sender rate next to median-fit goodput. A and C_far bars match except A 9000 P=8 (101 vs 95 Gbps); C_near goodput is far below its sender rate at every setting](../images/2026-12-04-iperf3-udp-send-vs-goodput.png)

| Facility | MTU | P | Sender (Gbps) | Goodput (Gbps) | Goodput / sender | Packet rate (Mpps) | Lossless runs | Max loss |
|---|---|---|---|---|---|---|---|---|
| A (ebpf) | 1500 | 4 | 9.5 | 9.6 | ~1 | 0.81 | **10/10** | 0 |
| A (ebpf) | 1500 | 8 | 17.3 | 16.8 | 0.97 | 1.43 | 3/10 | 3.8×10⁻² |
| A (ebpf) | 9000 | 4 | 56.9 | 56.5 | 0.99 | 0.79 | 0/10 | 4.1×10⁻² |
| A (ebpf) | 9000 | 8 | 101.1 | **94.7** | 0.94 | 1.32 | 0/10 | 1.5×10⁻¹ |
| C_near (Perlmutter) | 1500 | 4 | 10.3 | 8.1 | 0.79 | 0.69 | 0/10 | 2.0×10⁻¹ |
| C_near (Perlmutter) | 1500 | 8 | 21.6 | 14.7 | 0.68 | 1.25 | 0/10 | 5.4×10⁻¹ |
| C_near (Perlmutter) | 9000 | 4 | 57.8 | 34.0 | 0.59 | 0.47 | 0/10 | 6.6×10⁻¹ |
| C_near (Perlmutter) | 9000 | 8 | 104.4 | 42.7 | 0.41 | 0.59 | 0/10 | 7.3×10⁻¹ |
| C_far (LUX) | 1500 | 4 | 8.8 | 8.8 | 1 | 0.75 | 9/10 | 1.1×10⁻⁵ |
| C_far (LUX) | 1500 | 8 | 5.6 | 5.6 | 1 | 0.48 | 10/10 | 0 |
| C_far (LUX) | 9000 | 4 | 55.9 | 56.0 | 1 | 0.78 | 8/10 | 6.4×10⁻⁴ |
| C_far (LUX) | 9000 | 8 | 34.0 | 33.8 | 1 | 0.47 | 10/10 | 0 |

The table is kept as CSV in [`scripts/submission-plots/data/iperf3_udp_three_facilities.csv`](../../scripts/submission-plots/data/iperf3_udp_three_facilities.csv). Lossless runs: reps with zero lost datagrams at every volume. Max loss: the worst lost/sent fraction over the 40 volume transfers of a case (`table.py`).

**What the table shows**

1. **The packet rate is the limit, not bytes.** At every facility the packet rate depends on P, not on the datagram size, so 8972 B datagrams carry ~6× the data of 1472 B ones.
2. **One sender thread per stream, each at 100% of a core** (sender CPU ~398% at P=4, ~790% at P=8) at all three sites. At LUX, 4 streams send *less* than 1 (8.8 vs 15.5 Gbps at 1500 B; 55.9 vs 69.1 Gbps at 8972 B) and 8 less than 4; kernel contention between the sender threads is suspected, not diagnosed. Perlmutter and ebpf senders scale from 4 to 8 streams.
3. **ebpf (A): the receiver's socket buffer.** `Udp.RcvbufErrors` on ebpf2201 rose by ~172M over the sweep. At 8972 B every run loses (~0.2% per transfer at P=4, up to 5.6% at P=8 and 100 GiB). A few runs were 2–5× slower than the rest of their case (shared testbed), which is why the fit uses per-volume medians.
4. **Perlmutter (C_near): the receiver's packet processing.** The receiver delivers 0.4–0.6 Mpps at 8972 B and 0.75–1.25 Mpps at 1472 B, almost all of it kernel time. `RcvbufErrors` explains ~100% of the loss at 1500/P=4 but only 3–43% elsewhere, so most drops are below the socket (NIC ring or backlog; not recorded). At 1500/P=8 the runs are bimodal (fast sender 19–25 Gbps with 10–54% loss, slow sender 5–11 Gbps with ≤7% loss), probably where the unpinned sender threads land.
5. **LUX (C_far): the sender.** Goodput equals the sender rate within 0.6%. A 512 MiB buffer (job 461122) *lowers* the 4-stream rate by about a third (55.9 → 34.1 Gbps), not diagnosed. TCP for comparison: one stream ~100–110 Gbps, 4 streams 175 Gbps (1500) and 240 Gbps (9000).

## 3. What this means for the streaming runs

- An unpaced UDP sender measures whichever side is slower. At A and C_near it is the receiver; there the goodput is an upper bound on the delivered rate at that loss, not a lossless rate.
- The rate that matters for the return paths is what a **DAOS worker node** at A takes in without loss from a **paced** sender. The [receiver-capacity ladder](2026-12-05-receiver-capacity-ladder.md) measures it: 16 paced iperf3 streams are lossless up to 1.6 Mpps at 1472 B, and at 8972 B lose from 0.3 Mpps.
- LUX P=8 ran on a different node pair (lux113/114) from P=4 (lux013/014); a 4-stream rerun on lux113/114 would separate the node from the stream count.

## 4. Open

1. Perlmutter: record `ethtool -S hsn0` and `/proc/net/softnet_stat` before and after each case; pin to `hsn0`'s NUMA node 2 (`NUMA_PIN=1`); sweep a paced `-b` to find the receiver's lossless rate.
2. ebpf: the same volume runs with a 256 MiB `-w`, to compare with LUX at equal settings.
3. LUX: why 4 and 8 sender threads send less than 1, and why a 512 MiB buffer slows the sender.

## 5. Reproducing

In lux-network-tests (needs matplotlib):

```bash
cd iperf3-bench
python table.py ../perlmutter/results/62663011 ../perlmutter/results/62663013 \
    ../perlmutter/results/62663014+62666639 ../perlmutter/results/62663016
python plot_send_goodput.py A=../ebpf/results/ebpf-20261204,../ebpf/results/tput-20261205 \
    'C_near=../perlmutter/results/62663011,../perlmutter/results/62663013,../perlmutter/results/62663014+62666639,../perlmutter/results/62663016' \
    C_far=../lux/results/460939,../lux/results/461412      # -> plot-figures/udp_send_vs_goodput.pdf, prints the table
```

The site write-ups (`lux/lux-results.md`, `ebpf/ebpf-results.md`, `perlmutter/perlmutter-results.md`) give the job commands, per-case tables and transfer times.
