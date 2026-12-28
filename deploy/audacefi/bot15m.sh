#!/bin/bash
# The Season 5 exerciser bot (factory PLAN §17 topic 17): DonchianBreakoutEth15m, dry-run,
# API on 127.0.0.1:8081. Pairs: user_data/config.json (ETH/USDT only until 2026-12-26; one pair per lane since). Recreates the container as it was started on
# 2026-12-07. Files: ~/audacefi/bot15m/{strategy,user_data}; secrets/ft15.docker.env holds
# the API password and JWT secret; secrets/ft15.env gives the forwarder FT_API_URL/FT_API_PASS.
set -eu; H=$HOME/audacefi
docker ps -a --format '{{.Names}}' | grep -qx ft-eth15m && { echo "container ft-eth15m exists (docker start ft-eth15m, or docker rm it first)"; exit 1; }
docker run -d --name ft-eth15m --restart unless-stopped \
  --env-file $H/secrets/ft15.docker.env \
  -p 127.0.0.1:8081:8080 \
  -v $H/bot15m/user_data:/freqtrade/user_data \
  -v $H/bot15m/strategy:/factory/strategy:ro \
  freqtradeorg/freqtrade:2026.8 trade --config /freqtrade/user_data/config.json \
  --strategy DonchianBreakoutEth15m --strategy-path /factory/strategy
