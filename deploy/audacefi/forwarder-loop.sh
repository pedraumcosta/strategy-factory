#!/bin/bash
# Forwarder supervisor. Waits for the season start, creates the state once (the wallet
# is USDC only before the start), then runs the forwarder. The forwarder exits on any
# halt; it is restarted ONLY for the two halts where nothing was sent and nothing is
# pending in doubt: the bot's API unreachable, or the bot not running.
cd $H/factory
now() { date -u +%s; }; start=$(date -u -d "$SEASON_START" +%s)
while [ $(now) -lt $((start + 120)) ]; do echo "{\"event\":\"waiting-for-season-start\",\"at\":\"$(date -u +%FT%TZ)\"}"; sleep $(( (start + 120 - $(now)) > 600 ? 600 : (start + 120 - $(now)) )); done
[ -f "$AUDACEFI_STATE" ] || python3 -m factory.observer.forwarder init
sleep ${LANE_DELAY:-0}      # lanes poll 20 s apart, so two tokens signalling on one candle do not hit the wallet together
while :; do
  last=$(python3 -m factory.observer.forwarder run | tee /dev/stderr | tail -1)
  case "$last" in
    *'"reason": "freqtrade unreachable'*|*'"reason": "bot state'*) sleep 60 ;;
    *) echo '{"event":"STOPPED","note":"operator needed: read the halt above"}'; break ;;
  esac
done
