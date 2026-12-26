#!/bin/bash
# Stop the run: every lane's gateway and forwarder (tmux servers "audacefi-lane-*") and the
# end-read server. The bot container is left running unless --bot is given. Refuses while any
# lane's league position is not a confirmed flat with nothing pending, unless --force (that
# position then stays open until the run is started again or it is closed by hand in AudaceFi Swap).
set -u; H=$HOME/audacefi; . $H/season.env; SD=$H/state/$SEASON
bad=0
for f in $SD/lanes/*/forwarder.json; do
  [ -f "$f" ] || continue                      # a lane that never reached the season start has no state: nothing was sent
  st=$(cat $f); L=$(basename $(dirname $f))
  case "$st" in
    *'"confirmed": "flat"'*'"pending": null'*) echo "lane $L: $st" ;;
    *) echo "lane $L is NOT a confirmed flat: $st"; bad=1 ;;
  esac
done
if [ $bad = 1 ] && [[ " $* " != *" --force "* ]]; then echo "refusing; pass --force to stop anyway"; exit 1; fi
for sock in /tmp/tmux-$(id -u)/audacefi-lane-*; do [ -S "$sock" ] && tmux -S "$sock" kill-server 2>/dev/null; done
tmux -L audacefi kill-server 2>/dev/null; sleep 2
pgrep -f "^node .*run\.mjs --config" >/dev/null && { echo "a gateway process is still running"; exit 1; }
rm -f $SD/lanes/*/state/gateway.lock
[[ " $* " == *" --bot "* ]] && docker stop ft-eth15m
echo "stopped."
