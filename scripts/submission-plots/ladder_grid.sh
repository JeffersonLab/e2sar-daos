# ladder_grid.sh: the grid of the receiver-capacity ladder, sourced by ladder_recv.sh and ladder_send.sh
# so both sides walk it in the same order. grid prints "rep mtu event_bytes rate_gbps events" per run.
: "${RUN:=$HOME/e2sar_run/ladder}"
: "${REPS:=3}"; : "${T:=60}"                               # runs per point; seconds of sending per run
: "${RATES_9000:=10 20 30 40 50 60}"                      # Gbps, 1 MiB events (the 4-C synthetic runs)
: "${RATES_1500:=2.5 5 7.5 10 12.5 15}"                   # Gbps, 171 KiB events (the 4-C end-to-end run)
# MTU sweep (SWEEP=pps or gbps; use its own RUN): SWEEP_SIZE-byte events (default 1 MiB) at each MTU in MTUS, either at a fixed packet rate
# SWEEP_MPPS per node (rate = Mpps x (MTU - 64) x 8, the E2SAR payload per packet) or at a fixed SWEEP_GBPS. Defaults
# are the E2E per-node packet rate (0.91 Mpps: 10.5 Gbps at MTU 1500, 65 Gbps at 9000) and 10 Gbps (an R4 point at both MTUs).
: "${SWEEP:=}"; : "${SWEEP_SIZE:=1048576}"; : "${MTUS:=1500 3000 4500 6000 7500 9000}"; : "${SWEEP_MPPS:=0.91}"; : "${SWEEP_GBPS:=10}"
grid() {
	local rep r m
	if [ -n "$SWEEP" ]; then
		for rep in $(seq 1 "$REPS"); do
			for m in $MTUS; do
				if [ "$SWEEP" = pps ]; then r=$(awk -v p=$SWEEP_MPPS -v m=$m 'BEGIN{printf "%.3f", p * (m - 64) * 8 / 1e3}'); else r=$SWEEP_GBPS; fi
				echo "$rep $m $SWEEP_SIZE $r $(awk -v r=$r -v t=$T -v z=$SWEEP_SIZE 'BEGIN{printf "%d", r*1e9*t/8/z}')"
			done
		done
		return
	fi
	for rep in $(seq 1 "$REPS"); do
		for r in $RATES_9000; do echo "$rep 9000 1048576 $r $(awk -v r=$r -v t=$T 'BEGIN{printf "%d", r*1e9*t/8/1048576}')"; done
		for r in $RATES_1500; do echo "$rep 1500 175104 $r $(awk -v r=$r -v t=$T 'BEGIN{printf "%d", r*1e9*t/8/175104}')"; done
	done
}
