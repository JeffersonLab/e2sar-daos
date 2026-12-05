#!/bin/bash
# ladder_recv.sh STEP: receiver side (ebpf2201) of the receiver-capacity ladder, one step over the whole grid.
#   STEP  dryrun  e2sar_daos_recv --dryrun (reassemble, then discard), node to node
#         daos    e2sar_daos_recv into DAOS (POOL), node to node
#         lb      e2sar_daos_recv into DAOS (POOL), through the LB in ~/e2sar_instance.env (--withcp)
# Run ladder_send.sh STEP on ebpf2203 at the same time; the two meet through files in
# $RUN/<STEP>/<tag>/ (shared $HOME): recv writes "ready", send writes "sent" (events sent, sender log).
# Grid (same order on both sides, from ladder_grid.sh): REPS x {1 MiB @ MTU 9000, 171 KiB @ MTU 1500} x rates.
# Per run: events left = sent - committed (or - reassembled with --dryrun), NIC/UDP counters
# (scripts/e2sar_nicmon.sh), one line in $RUN/<STEP>/results.csv. The DAOS container is destroyed after every run.
# Pool guard (DAOS steps): before a run, wait until the pool has >= GUARD_START_TB free and its fullest target
# >= GUARD_START_MIN_GB; during a run, every 5 s, if free < GUARD_STOP_TB or a target < GUARD_STOP_MIN_GB, write
# ABORT (the sender kills e2sar_perf at once), stop the receiver, destroy the container and end the step.
source ~/.bashrc >/dev/null 2>&1 || true
set -u
STEP=${1:?usage: ladder_recv.sh dryrun|daos|lb}
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/ladder_grid.sh"
: "${RECV_IP:=129.57.178.85}"; : "${PORT:=20600}"; : "${NIC:=enp1s0f1np1}"; : "${POOL:=sc-demo}"
: "${GUARD_START_TB:=1.2}"; : "${GUARD_START_MIN_GB:=35}"; : "${GUARD_STOP_TB:=0.8}"; : "${GUARD_STOP_MIN_GB:=25}"
: "${E2SAR_DAOS_BUILD:=$HOME/daq/e2sar-daos/build}"; : "${NICMON:=$HOME/daq/e2sar-daos/scripts/e2sar_nicmon.sh}"
# seen DIR: list DIR so NFS drops its cached "no such file" answers (see ladder_send.sh)
seen() { ls -a "$1" > /dev/null 2>&1; }
BIN=$E2SAR_DAOS_BUILD/bin; S=$RUN/$STEP; mkdir -p "$S"; rm -f "$S/ABORT" "$S/DONE"

case $STEP in
	dryrun) URI="ejfat://useless@10.10.10.10:1234/lb/1?data=$RECV_IP:$PORT"; CP=(); THREADS=16; SINK=(--dryrun) ;;
	daos)   URI="ejfat://useless@10.10.10.10:1234/lb/1?data=$RECV_IP:$PORT"; CP=(); THREADS=16; SINK=() ;;
	lb)     source ~/e2sar_instance.env; URI=$EJFAT_URI; CP=(--withcp); THREADS=16; SINK=() ;;
	*) echo "bad STEP"; exit 1 ;;
esac
# node to node, ladder_send.sh runs 16 senders, one per port (20600-20615); through the
# LB, all 16 registered ports get events: 16 busy receive threads either way

# pool_free: "<free TB> <min target GB>" of the NVMe tier
pool_free() {
	daos pool query "$POOL" 2>/dev/null | awk '/Storage tier 1/{t=1} t && /Free:/{
		u=$3; v=$2+0; gsub(",", "", u); if (u=="GB") v/=1000; else if (u=="PB") v*=1000; else if (u=="MB") v/=1e6
		split($4, a, ":"); m=a[2]+0; mu=$5; gsub(",", "", mu); if (mu=="TB") m*=1000; else if (mu=="MB") m/=1000
		print v, m; exit }'
}
guard_ok() { # guard_ok MIN_TB MIN_GB
	read -r f m <<< "$(pool_free)"
	[ -n "${f:-}" ] && awk -v f="$f" -v m="$m" -v a="$1" -v b="$2" 'BEGIN{exit !(f >= a && m >= b)}'
}

[ -s "$S/results.csv" ] || echo "tag,step,mtu,size,rate_gbps,rep,sent,received,lost,loss_rate,lost_in_reassembly,enqueue_loss,failed,send_gbps,ingest_gbps,rx_discards_phy,rx_out_of_buffer,udp_rcvbuf_errors,ip_in_discards,pool_free_tb_after" > "$S/results.csv"
echo "$(date +%T) $STEP: receiver $RECV_IP, $THREADS threads, pool $POOL; $(pool_free | awk '{print "pool free " $1 " TB, fullest target " $2 " GB"}')"

while read -r rep mtu size rate n <&3; do
	tag=${STEP}_m${mtu}_r${rate}_${rep}; D=$S/$tag; rm -rf "$D"; mkdir -p "$D"
	CONT=ladder-$tag
	if [ ${#SINK[@]} -eq 0 ]; then
		for ((w = 0; w < 120; w++)); do guard_ok "$GUARD_START_TB" "$GUARD_START_MIN_GB" && break; sleep 10; done
		guard_ok "$GUARD_START_TB" "$GUARD_START_MIN_GB" || { echo "pool guard: not enough free space after 20 min: $(pool_free)"; touch "$S/ABORT"; break; }
		daos cont destroy "$POOL" "$CONT" >/dev/null 2>&1
		DAOS=(--pool "$POOL" --cont-name "$CONT")
	else DAOS=(); fi
	if [ "$size" -ge 1000000 ]; then TMO=10000 DEQ=32 INF=256; else TMO=500 DEQ=16 INF=128; fi
	NIC=$NIC bash "$NICMON" start "$D" >/dev/null 2>&1
	"$BIN/e2sar_daos_recv" -u "$URI" "${CP[@]}" --ip "$RECV_IP" --port "$PORT" --threads $THREADS -b 1073741824 \
		--timeout $TMO --deq $DEQ --inflight $INF --chunk 1024 --timing-csv "$D/timing.csv" "${SINK[@]}" "${DAOS[@]}" > "$D/recv.log" 2>&1 < /dev/null &
	PID=$!
	ok=0
	for ((i = 0; i < 90; i++)); do
		sleep 1; kill -0 $PID 2>/dev/null || break
		grep -q Receiving "$D/recv.log" || continue
		if [ "$STEP" = lb ]; then
			"$E2SAR_BIN/lbadm" --status 2>/dev/null | grep "IP Address=$RECV_IP, UDP Port=$PORT," | grep -q 'slotsassigned=[1-9]' || continue
		fi
		ok=1; break
	done
	if [ $ok = 0 ]; then echo "$tag: receiver not ready: $(tail -2 "$D/recv.log")"; kill -INT $PID 2>/dev/null; wait $PID
		NIC=$NIC bash "$NICMON" stop "$D" >/dev/null 2>&1; touch "$D/skip" "$D/ready"; continue; fi
	touch "$D/ready"
	# wait for the sender, watching the pool
	abort=0; t=0
	while seen "$D"; [ ! -e "$D/sent" ]; do
		sleep 1; t=$((t + 1))
		if [ ${#DAOS[@]} -gt 0 ] && [ $((t % 5)) = 0 ] && ! guard_ok "$GUARD_STOP_TB" "$GUARD_STOP_MIN_GB"; then
			touch "$S/ABORT"; abort=1; echo "$tag: POOL GUARD tripped ($(pool_free)); sender told to stop"; break; fi
		[ $t -gt 900 ] && { echo "$tag: no sender after 900 s"; touch "$S/ABORT"; abort=1; break; }
	done
	# then until every event is in, or 15 s with no progress
	sent=$(awk '{print $1}' "$D/sent" 2>/dev/null); sent=${sent:-0}; last=-1; idle=0
	while [ $abort = 0 ]; do
		if [ ${#SINK[@]} -eq 0 ]; then n=$(grep -oP 'committed \K\d+(?= evts)' "$D/recv.log" | tail -1)
		else n=$(grep -oP ' in \K\d+(?= evts)' "$D/recv.log" | tail -1); fi
		n=${n:-0}; [ "$n" -ge "$sent" ] && break
		if [ "$n" = "$last" ]; then idle=$((idle + 1)); [ $idle -ge 15 ] && break; else idle=0; last=$n; fi
		if [ ${#DAOS[@]} -gt 0 ] && ! guard_ok "$GUARD_STOP_TB" "$GUARD_STOP_MIN_GB"; then touch "$S/ABORT"; abort=1; break; fi
		sleep 1
	done
	sleep 2; kill -INT $PID; wait $PID
	NIC=$NIC bash "$NICMON" stop "$D" >/dev/null 2>&1; NIC=$NIC bash "$NICMON" report "$D" > "$D/nic_report.txt" 2>&1
	[ ${#DAOS[@]} -gt 0 ] && daos cont destroy "$POOL" "$CONT" >/dev/null 2>&1
	g() { grep -oP "$1:\s+\K[0-9]+" "$D/recv.log" | tail -1; }
	if [ ${#SINK[@]} -eq 0 ]; then got=$(g 'Events committed'); else got=$(g 'Events reassembled'); fi
	got=${got:-0}; lost=$((sent - got))
	ingest=$(grep -oP 'Ingest throughput:\s+\K[0-9.]+' "$D/recv.log"); sgbps=$(awk '{print $2}' "$D/sent" 2>/dev/null)
	# nr NAME: change of counter NAME between the nicmon before/after snapshots ("name=value" fields)
	nr() { cat "$D"/nic_before_*.txt "$D"/nic_after_*.txt 2>/dev/null | awk -v k="$1" '{for (i = 1; i <= NF; i++) {split($i, a, "="); if (a[1] == k) v[n++] = a[2]}} END{if (n == 2) print v[1] - v[0]}'; }
	echo "$tag,$STEP,$mtu,$size,$rate,$rep,$sent,$got,$lost,$(awk -v l=$lost -v s=$sent 'BEGIN{printf "%.3g", s ? l / s : 0}'),$(g 'Lost in reassembly'),$(g 'Lost in enqueue'),$(g 'Events failed'),${sgbps:-},${ingest:-},$(nr rx_discards_phy),$(nr rx_out_of_buffer),$(nr Udp.RcvbufErrors),$(nr Ip.InDiscards),$(pool_free | awk '{print $1}')" >> "$S/results.csv"
	echo "$(date +%T) $tag: sent $sent, lost $lost ($(tail -1 "$S/results.csv" | cut -d, -f10)), ingest ${ingest:-?} Gbps"
	[ $abort = 1 ] && { echo "step aborted"; break; }
done 3< <(grid)
touch "$S/DONE"; echo "$(date +%T) $STEP done"
