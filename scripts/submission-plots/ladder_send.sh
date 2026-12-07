#!/bin/bash
# ladder_send.sh STEP: sender side (ebpf2203) of the receiver-capacity ladder; see ladder_recv.sh.
# For each run of the grid: waits for $RUN/<STEP>/<tag>/ready, sends the events with e2sar_perf
# (1 GiB send buffer, paced at the run's rate), writes "<events> <Gbps>" to <tag>/sent.
#   node to node (dryrun, daos): NSEND (16) e2sar_perf processes, process i to port PORT+i at rate/NSEND and data id
#     4321+i (e2sar_perf ignores -e, so event numbers overlap across senders); without an LB, e2sar_perf sends every packet to its URI's one data port, so a
#     single process loads a single receive thread (~0.2 Mpps).
#   lb: one e2sar_perf with 16 sockets; the LB spreads the events over the receiver's ports.
# Kills e2sar_perf at once if the receiver writes $RUN/<STEP>/ABORT (pool guard), and stops.
source ~/.bashrc >/dev/null 2>&1 || true
set -u
STEP=${1:?usage: ladder_send.sh dryrun|daos|lb}
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/ladder_grid.sh"
: "${SEND_IP:=129.57.178.86}"; : "${RECV_IP:=129.57.178.85}"; : "${PORT:=20600}"; : "${NSEND:=16}"
S=$RUN/$STEP
# seen DIR: list DIR so this node's NFS client drops its cached "no such file" answers (else a file the other
# node just made stays invisible here for 40-50 s)
seen() { ls -a "$1" > /dev/null 2>&1; }
case $STEP in
	dryrun|daos) URI="ejfat://useless@10.10.10.10:1234/lb/1?data=$RECV_IP:$PORT"; CP=() ;;
	lb) source ~/e2sar_instance.env; URI=$EJFAT_URI; CP=(--withcp) ;;
	*) echo "bad STEP"; exit 1 ;;
esac
while read -r rep mtu size rate n <&3; do
	tag=${STEP}_m${mtu}_r${rate}_${rep}; D=$S/$tag
	for ((i = 0; i < 9000; i++)); do seen "$D"; seen "$S"; [ -e "$D/ready" ] || [ -e "$S/ABORT" ] && break; sleep 0.2; done
	[ -e "$S/ABORT" ] && { echo "ABORT before $tag"; break; }
	[ -e "$D/skip" ] && { echo "$tag skipped by receiver"; continue; }
	PIDS=(); t0=$(date +%s.%N)
	if [ "$STEP" = lb ]; then
		"$E2SAR_BIN/e2sar_perf" -s -u "$URI" "${CP[@]}" --ip "$SEND_IP" --mtu "$mtu" -l "$size" -n "$n" --rate "$rate" \
			--sockets 16 -b 1073741824 > "$D/send.log" 2>&1 < /dev/null &
		PIDS+=($!)
	else
		m=$((n / NSEND)); n=$((m * NSEND)); r=$(awk -v r=$rate -v k=$NSEND 'BEGIN{printf "%.4f", r / k}')
		for ((k = 0; k < NSEND; k++)); do
			"$E2SAR_BIN/e2sar_perf" -s -u "ejfat://useless@10.10.10.10:1234/lb/1?data=$RECV_IP:$((PORT + k))" \
				--ip "$SEND_IP" --mtu "$mtu" -l "$size" -n "$m" --dataid $((4321 + k)) --rate "$r" --sockets 1 -b 1073741824 \
				> "$D/send_$k.log" 2>&1 < /dev/null &
			PIDS+=($!)
		done
	fi
	while :; do
		alive=0; for p in "${PIDS[@]}"; do kill -0 $p 2>/dev/null && alive=1; done; [ $alive = 0 ] && break
		seen "$S"; [ -e "$S/ABORT" ] && { kill -9 "${PIDS[@]}" 2>/dev/null; echo "$tag: ABORT, sender killed"; break; }
		sleep 0.5
	done
	rc=0; for p in "${PIDS[@]}"; do wait $p || rc=$?; done; t1=$(date +%s.%N)
	echo "$n $(awk -v n=$n -v s=$size -v a=$t0 -v b=$t1 'BEGIN{printf "%.2f", n*s*8/(b-a)/1e9}') rc=$rc" > "$D/sent"
	echo "$(date +%T) $tag: sent $n events (rc $rc)"
	[ -e "$S/ABORT" ] && break
done 3< <(grid)
echo "$(date +%T) $STEP sender done"
