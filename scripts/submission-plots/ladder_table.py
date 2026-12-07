#!/usr/bin/env python3
"""ladder_table.py [--csv OUT.csv] RESULTS.csv [RESULTS.csv ...]: Markdown tables of the receiver-capacity ladder (R2-R4) or the
R4 MTU sweep, one row per (step, MTU, event size, target rate).

Each RESULTS.csv is a ladder_recv.sh results.csv with the send_errors column of ladder_send_errors.sh appended
(without it, send_errors counts as 0). Events the sender failed to send (sendmsg EPERM) are taken out of the loss,
as in ladder_plot.py: loss = (lost - send_errors) / (sent - send_errors).
Per row: runs, lossless runs, median and max loss, the median ingest Gbps and packet rate per node (ingest Gbps over
the E2SAR payload of a packet, MTU - 64 B), the summed rx_discards_phy and rx_out_of_buffer over the runs, events
lost in reassembly, and the rest ("whole events missing": events lost with no fragment reassembled, not explained by
send errors). With --csv, the same rows are also written to OUT.csv, unformatted (the summaries kept in
data/ladder/summary.csv and data/mtu_sweep/summary.csv). Python 3, standard library only."""
import csv, sys, statistics as st
from collections import defaultdict

args, out = sys.argv[1:], None
if args[:1] == ["--csv"]:
    out, args = args[1], args[2:]
rows, table = defaultdict(list), []
for f in args:
    for r in csv.DictReader(open(f)):
        rows[(r["step"], int(r["mtu"]), int(r["size"]), float(r["rate_gbps"]))].append(r)

i = lambda x: int(x or 0)
print("| Step | MTU | Event | Target Gbps | Ingest Gbps | Mpps | Lossless | Median loss | Max loss | rx_discards_phy | rx_out_of_buffer | Lost in reassembly | Whole events missing | Send errors |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
ORDER = {"dryrun": 0, "daos": 1, "lb": 2}
for (step, mtu, size, rate), rs in sorted(rows.items(), key=lambda kv: (ORDER.get(kv[0][0], 9), -kv[0][2], kv[0][1], kv[0][3])):
    loss, reas, rest, se = [], 0, 0, 0
    for r in rs:
        s, l, e = i(r["sent"]), i(r["lost"]), i(r.get("send_errors"))
        loss.append(max(l - e, 0) / (s - e) if s > e else 0.0)
        reas += i(r["lost_in_reassembly"]); rest += max(l - e - i(r["lost_in_reassembly"]), 0); se += e
    g = st.median(float(r["ingest_gbps"]) for r in rs)
    f = lambda x: "0" if x == 0 else f"{x:.1e}"
    table.append({"step": step, "mtu": mtu, "event_bytes": size, "target_gbps": f"{rate:g}", "ingest_gbps": f"{g:.3f}",
                  "mpps": f"{g * 1e3 / 8 / (mtu - 64):.4f}", "runs": len(rs), "lossless_runs": sum(x == 0 for x in loss),
                  "median_loss": f"{st.median(loss):.3g}", "max_loss": f"{max(loss):.3g}",
                  "rx_discards_phy": sum(i(r["rx_discards_phy"]) for r in rs),
                  "rx_out_of_buffer": sum(i(r["rx_out_of_buffer"]) for r in rs),
                  "lost_in_reassembly": reas, "whole_events_missing": rest, "send_errors": se})
    print(f"| {step} | {mtu} | {'1 MiB' if size == 1048576 else '171 KiB'} | {rate:g} | {g:.2f} | {g * 1e3 / 8 / (mtu - 64):.2f} | "
          f"{sum(x == 0 for x in loss)}/{len(rs)} | {f(st.median(loss))} | {f(max(loss))} | "
          f"{sum(i(r['rx_discards_phy']) for r in rs):,} | {sum(i(r['rx_out_of_buffer']) for r in rs):,} | {reas:,} | {rest:,} | {se:,} |")
if out:
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
