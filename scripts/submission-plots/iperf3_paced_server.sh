#!/bin/bash
# iperf3_paced_server.sh OUT_DIR: receiver side of the paced iperf3 UDP sweep (the kernel's receive
# capacity of an ebpf node, configured like e2sar_daos_recv: 16 streams, the 1 GiB default socket buffer).
# Starts an iperf3 server and samples the NIC and UDP drop counters every second into OUT_DIR/counters.csv
# until the client (iperf3_paced_client.sh, other node, same OUT_DIR in the shared $HOME) writes OUT_DIR/DONE.
# Start it first, with nohup; the client waits for OUT_DIR/READY.
# Settings: SIP (this node's data-plane address, default ebpf2201 129.57.178.85), PORT (5303), NIC, IPERF3.
: "${SIP:=129.57.178.85}"; : "${PORT:=5303}"; : "${NIC:=enp1s0f1np1}"
: "${IPERF3:=/nvme/baldin/iperf3-alma-9.6/bin/iperf3}"
R=${1:?usage: iperf3_paced_server.sh OUT_DIR}; mkdir -p "$R"; rm -f "$R/DONE"
{ hostname; uname -r; ip -o link show $NIC; sysctl net.core.rmem_default net.core.rmem_max net.core.netdev_max_backlog
  ethtool -g $NIC; ethtool -l $NIC; } > "$R/node_server.txt" 2>&1
$IPERF3 -s -B $SIP -p $PORT -D -I "$R/server.pid" --logfile "$R/server.log"
echo "epoch_ns,rx_discards_phy,rx_out_of_buffer,rx_packets_phy,udp_in,udp_inerr,udp_rcvbuferr" > "$R/counters.csv"
touch "$R/READY"
while [ ! -e "$R/DONE" ]; do
	e=$(ethtool -S $NIC | awk '/ rx_discards_phy:/{a=$2} / rx_out_of_buffer:/{b=$2} / rx_packets_phy:/{c=$2} END{print a","b","c}')
	u=$(awk '/^Udp: [0-9]/{print $2","$4","$6}' /proc/net/snmp)
	echo "$(date +%s%N),$e,$u" >> "$R/counters.csv"; sleep 1
done
kill "$(cat "$R/server.pid")"; rm -f "$R/READY"
