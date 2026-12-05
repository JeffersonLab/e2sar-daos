#!/usr/bin/env python3
"""iperf3_paced_analyze.py OUT_DIR: results of a paced iperf3 UDP sweep (iperf3_paced_client.sh / _server.sh).
Per run: sent packet rate, received Gbps, iperf3 packet loss, and the receiver's rx_discards_phy,
rx_out_of_buffer and UDP RcvbufErrors over the run's window (from OUT_DIR/counters.csv).
Writes OUT_DIR/per_run.csv and prints one line per (MTU, offered Mpps). Python 3, standard library only."""
import csv, json, sys, statistics as st
from collections import defaultdict

R = sys.argv[1]
cnt = list(csv.DictReader(open(f"{R}/counters.csv")))
cnt = [{k: int(v) for k, v in r.items()} for r in cnt]


def delta(t0, t1, key):
    # last sample at/before t0, first sample at/after t1
    before = [r for r in cnt if r["epoch_ns"] <= t0]
    after = [r for r in cnt if r["epoch_ns"] >= t1]
    if not before or not after:
        return None
    return after[0][key] - before[-1][key]


rows = []
for r in csv.DictReader(open(f"{R}/runs.csv")):
    mtu, m, rep = int(r["mtu"]), float(r["mpps_target"]), int(r["rep"])
    f = f"{R}/paced_mtu{mtu}_M{r['mpps_target']}_r{rep}.json"
    try:
        j = json.load(open(f))
    except Exception:
        rows.append(dict(mtu=mtu, m=m, rep=rep, err="bad json")); continue
    if "error" in j:
        rows.append(dict(mtu=mtu, m=m, rep=rep, err=j["error"])); continue
    s = j["end"]["sum"]
    pk, lost = s["packets"], s["lost_packets"]
    secs = s["seconds"]
    rv = j["end"].get("sum_received", s)   # the receiver's view: packets expected, lost, its own seconds
    recv_mpps = (rv["packets"] - rv["lost_packets"]) / rv["seconds"] / 1e6
    t0, t1 = int(r["start_ns"]), int(r["end_ns"])
    rows.append(dict(mtu=mtu, m=m, rep=rep, sent_mpps=pk / secs / 1e6, recv_mpps=recv_mpps,
                     recv_gbps=(pk - lost) * (mtu - 28) * 8 / secs / 1e9,
                     loss=lost / pk if pk else None, lost=lost,
                     nic=delta(t0, t1, "rx_discards_phy"), oob=delta(t0, t1, "rx_out_of_buffer"),
                     rcvbuf=delta(t0, t1, "udp_rcvbuferr"),
                     cpu_rx=j["end"].get("cpu_utilization_percent", {}).get("remote_total"),
                     cpu_tx=j["end"].get("cpu_utilization_percent", {}).get("host_total")))

with open(f"{R}/per_run.csv", "w") as fh:
    keys = ["mtu", "m", "rep", "sent_mpps", "recv_mpps", "recv_gbps", "lost", "loss", "nic", "oob", "rcvbuf", "cpu_rx", "cpu_tx", "err"]
    w = csv.DictWriter(fh, keys); w.writeheader(); [w.writerow(x) for x in rows]

g = defaultdict(list)
for x in rows:
    g[(x["mtu"], x["m"])].append(x)
print(f"{'MTU':>5} {'tgt':>5} {'sent':>6} {'Gbps':>6} {'lossless':>8} {'med loss':>9} {'max loss':>9} {'NICdisc':>9} {'oob':>9} {'rcvbuf':>9} {'cpuRX%':>6}")
for (mtu, m), xs in sorted(g.items()):
    ok = [x for x in xs if "err" not in x]
    if not ok:
        print(mtu, m, "errors:", [x["err"] for x in xs]); continue
    med = lambda k: st.median(x[k] for x in ok if x[k] is not None)
    print(f"{mtu:>5} {m:>5.2f} {med('sent_mpps'):>6.3f} {med('recv_gbps'):>6.2f} "
          f"{sum(x['lost'] == 0 for x in ok):>4}/{len(xs):<3} {med('loss'):>9.2e} {max(x['loss'] for x in ok):>9.2e} "
          f"{sum(x['nic'] or 0 for x in ok):>9} {sum(x['oob'] or 0 for x in ok):>9} {sum(x['rcvbuf'] or 0 for x in ok):>9} {med('cpu_rx'):>6.1f}")
