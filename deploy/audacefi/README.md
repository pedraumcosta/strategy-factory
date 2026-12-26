# AudaceFi league run — the gateway VM's scripts

Plan §17 topic 17. These run on the second VM (`audacefi-gateway`) under `~/audacefi/`,
and the VM's copies must stay byte-identical with this folder. They hold no secret and
none of the kit's code. The direct gateway itself (`run.mjs`, `gateway.mjs`,
`preflight.mjs`, …) stays outside this repo, beside the kit checkout, as registered.

| Script | What it does |
|---|---|
| `season.env` | The season's folder, start, forced-flat time and end-read time. The only file that changes between seasons. |
| `start.sh` | Preflight, config, then gateway, forwarder and the end read in `tmux -L audacefi`. Refuses while a gateway runs. |
| `autostart.sh` | Every 15 minutes: one read; when the registration reads `materialized` and ETH is eligible in that same season's allowlist, runs `start.sh` once and stops. Runs in its own tmux server, `-L audacefi-auto`. |
| `collect.sh` | Read-only collectors in tmux server `-L audacefi-collect`: a league read every 5 minutes and the bot's raw snapshot every 60 seconds, until `COLLECT_UNTIL`. |
| `stop.sh` | Kills the tmux session. Refuses unless the forwarder state is a confirmed flat with nothing pending (`--force`; `--bot` also stops the bot). |
| `read-state.sh` | Read-only record of the server's view (wallet, placement, discipline, account) into `state/<season>/reads/<UTC time>/`. Safe during a run. |
| `check.sh` | Preflight, config, dry start. Not during a run: the dry start opens the live journal. |
| `make-config.py` | Operator config from the preflight files. `--require-eligible` refuses until the asset is listed. |
| `forwarder-loop.sh` | Waits for the season start, creates the forwarder state once, restarts the forwarder only after the two halts where nothing was sent. |
| `bot15m.sh` | Recreates the exerciser bot's container (`DonchianBreakoutEth15m`, dry-run, ETH/USDT). |

**The API key.** `start.sh`, `read-state.sh` and `check.sh` read `AUDACEFI_API_KEY` from
`~/audacefi/secrets/audacefi.env` (owner-only) when that file exists, and otherwise ask
for it at a hidden prompt. The key is never passed on a command line, logged, or
committed; `.env` files are ignored by this repo.
