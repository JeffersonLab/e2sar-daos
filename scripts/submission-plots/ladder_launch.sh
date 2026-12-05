#!/bin/bash
# ladder_launch.sh SCRIPT ARGS...: start ~/daq/ladder-20261205/SCRIPT detached from the ssh session (setsid,
# nohup), logging to ~/e2sar_run/<SCRIPT without .sh>_<ARGS joined by _>.out. A plain nohup ... & inside
# ssh bash -s keeps ssh open, and the job dies with it.
cd ~/e2sar_run || exit 1
s=$1; shift; log=~/e2sar_run/$(basename "$s" .sh)_$(IFS=_; echo "$*").out
setsid nohup ~/daq/ladder-20261205/"$s" "$@" > "$log" 2>&1 < /dev/null &
echo "launched $s $* pid $! log $log"
