#!/bin/bash
# ladder_mtu_sweep.sh recv|send: after the R4 lb step ends on this node, run the two MTU sweeps through the LB
# (lb step, MTU 1500-9000 by 1500; see SWEEP in ladder_grid.sh), each with the 1 MiB synthetic frames and the
# 171 KiB (175104 B) simulated frames: first at a fixed packet rate, then at a fixed data rate.
# RUN ~/e2sar_run/ladder_mtu_<pps|gbps>_<1MiB|171KiB>.
# Start it on both nodes (ebpf2201 recv, ebpf2203 send); the two sides meet per run through ready/sent files.
ROLE=${1:?usage: ladder_mtu_sweep.sh recv|send}; HERE=$(cd "$(dirname "$0")" && pwd)
while pgrep -u "$USER" -f "ladder_$ROLE.sh lb" > /dev/null; do sleep 20; done   # R4 still running
for sw in pps gbps; do
	for fr in 1MiB:1048576 171KiB:175104; do
		R=$HOME/e2sar_run/ladder_mtu_${sw}_${fr%%:*}
		echo "$(date +%T) MTU sweep at fixed $sw, ${fr%%:*} frames"
		SWEEP=$sw SWEEP_SIZE=${fr#*:} RUN=$R "$HERE/ladder_$ROLE.sh" lb
		[ -e "$R/lb/ABORT" ] && { echo "pool guard ABORT, stopping"; exit 1; }
	done
done
echo "$(date +%T) MTU sweeps done"
