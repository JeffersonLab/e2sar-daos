#!/bin/bash
# ladder_send_errors.sh RESULTS.csv: print RESULTS.csv with a send_errors column appended, the sum over the
# run's e2sar_perf logs (<dir of RESULTS.csv>/<tag>/send*.log, "Completed, N packets sent, E errors").
# e2sar_perf counts a failed sendmsg (seen: EPERM, "Operation not permitted") as an error; each such packet
# loses one event on the sender, so ladder_plot.py takes them out of the receiver's loss.
R=$1; D=$(dirname "$R")
head -1 "$R" | sed 's/$/,send_errors/'
tail -n +2 "$R" | while IFS= read -r line; do
	tag=${line%%,*}
	e=$(cat "$D/$tag"/send*.log 2>/dev/null | awk '/Completed,/ {s += $5} END {print s + 0}')
	echo "$line,$e"
done
