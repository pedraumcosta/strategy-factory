#!/bin/bash
# Stop the run's gateway and forwarder (the tmux session). The bot container is left
# running unless --bot is given. Refuses while the league position is not a confirmed
# flat with nothing pending, unless --force (the ETH position then stays open until the
# run is started again or the position is closed by hand in AudaceFi Swap).
set -u; H=$HOME/audacefi; . $H/season.env; SD=$H/state/$SEASON
st=$(cat $SD/forwarder.json 2>/dev/null)
case "$st" in
  *'"confirmed": "flat"'*'"pending": null'*) ;;
  *) [[ " $* " == *" --force "* ]] || { echo "not a confirmed flat: $st"; echo "refusing; pass --force to stop anyway"; exit 1; } ;;
esac
tmux -L audacefi kill-server 2>/dev/null; sleep 2
pgrep -f "^node .*run\.mjs --config" >/dev/null && { echo "a gateway process is still running"; exit 1; }
rm -f $SD/state/gateway.lock
[[ " $* " == *" --bot "* ]] && docker stop ft-eth15m
echo "stopped. forwarder state: $st"
