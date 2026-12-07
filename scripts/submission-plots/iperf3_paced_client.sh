#!/bin/bash
# iperf3_paced_client.sh OUT_DIR: sender side of the paced iperf3 UDP sweep. Waits for OUT_DIR/READY
# (iperf3_paced_server.sh on the other node), then for each rep, MTU and offered aggregate packet rate
# runs P paced UDP streams (-b per stream = rate * (MTU-28) * 8 / P) for T seconds, with the server's
# per-interval report (--get-server-output). Writes OUT_DIR/paced_mtu<M>_M<Mpps>_r<rep>.json and
# OUT_DIR/runs.csv (start/end times, to match the server's counters), then OUT_DIR/DONE.
# Settings: SIP (server), CIP (this node), PORT, P (16), T (20 s), REPS (5), RATES_1500, RATES_9000 (Mpps).
set -u
: "${SIP:=129.57.178.85}"; : "${CIP:=129.57.178.86}"; : "${PORT:=5303}"
: "${IPERF3:=/nvme/baldin/iperf3-alma-9.6/bin/iperf3}"
: "${P:=16}"; : "${T:=20}"; : "${REPS:=5}"
: "${RATES_1500:=0.2 0.4 0.6 0.7 0.8 0.9 1.0 1.1 1.2 1.4 1.6}"
: "${RATES_9000:=0.1 0.2 0.3 0.4 0.5 0.6 0.7 0.8 0.9 1.0 1.2}"
R=${1:?usage: iperf3_paced_client.sh OUT_DIR}
while [ ! -e "$R/READY" ]; do sleep 1; done
{ hostname; uname -r; $IPERF3 --version | head -1; ip -o link show enp1s0f1np1; } > "$R/node_client.txt" 2>&1
echo "mtu,mpps_target,rep,bps_per_stream,start_ns,end_ns,rc" > "$R/runs.csv"
for rep in $(seq 1 $REPS); do for mtu in 1500 9000; do
	l=$((mtu - 28)); eval rates=\$RATES_$mtu
	for m in $rates; do
		bps=$(awk -v m=$m -v l=$l -v p=$P 'BEGIN{printf "%d", m*1e6*l*8/p}')
		f=$R/paced_mtu${mtu}_M${m}_r${rep}.json; t0=$(date +%s%N)
		timeout $((T + 40)) $IPERF3 -c $SIP -B $CIP -p $PORT -u -l $l -b $bps -P $P -t $T \
			--udp-counters-64bit --get-server-output -J > "$f"; rc=$?
		echo "$mtu,$m,$rep,$bps,$t0,$(date +%s%N),$rc" >> "$R/runs.csv"; sleep 3
	done; echo "$(date +%T) rep $rep mtu $mtu done"
done; done
touch "$R/DONE"; echo "$(date +%T) ALL DONE"
