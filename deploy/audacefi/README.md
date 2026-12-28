# AudaceFi league run — the gateway VM's scripts

Plan §17 topic 17. These run on the second VM (`audacefi-gateway`) under `~/audacefi/`,
and the VM's copies must stay byte-identical with this folder. They hold no secret and
none of the kit's code. The direct gateway itself (`run.mjs`, `gateway.mjs`,
`preflight.mjs`, …) stays outside this repo, beside the kit checkout, as registered.

| Script | What it does |
|---|---|
| `season.env` | The season's folder, start, forced-flat time, end-read time, and `LANES`: the tokens traded, each `SYMBOL:BOT_PAIR:BPS`. The only file that changes between seasons. Never change `LANES` during a season. |
| `start.sh` | Preflight, then for every lane its config, a dry start, and a gateway and forwarder in the lane's own tmux server (`-L audacefi-lane-SYMBOL`, port 8787 + the lane's position). A lane whose token is not eligible is left out. The end read runs in `tmux -L audacefi`. Refuses while a gateway runs. |
| `autostart.sh` | Every 15 minutes: one read; when the registration reads `materialized` and at least one lane's token is eligible in that same season's allowlist, runs `start.sh` once and stops. Runs in its own tmux server, `-L audacefi-auto`. |
| `collect.sh` | Read-only collectors in tmux server `-L audacefi-collect`: a league read every 5 minutes and the bot's raw snapshot every 60 seconds, until `COLLECT_UNTIL`. |
| `stop.sh` | Kills every lane's tmux server and the end read. Refuses unless every lane's forwarder state is a confirmed flat with nothing pending (`--force`; `--bot` also stops the bot). |
| `read-state.sh` | Read-only record of the server's view (wallet, placement, discipline, account) into `state/<season>/reads/<UTC time>/`. Safe during a run. |
| `check.sh` | Preflight, then config and dry start for every lane. Refuses during a run: the dry start opens the live journal. |
| `make-config.py` | One lane's operator config from the preflight files: `SYMBOL BOT_PAIR BPS PORT`. Computes the lane's position cap and journal budgets from the wallet's USDC and the pair's Binance price, and keeps them once the lane has run. `--require-eligible` refuses until the token is eligible on the season's own list. |
| `forwarder-loop.sh` | Waits for the season start, creates the forwarder state once, delays the lane's polling by `LANE_DELAY` seconds (lanes poll 20 s apart), restarts the forwarder only after the two halts where nothing was sent. |
| `bot15m.sh` | Recreates the exerciser bot's container (`DonchianBreakoutEth15m`, dry-run). Its pairs and `max_open_trades` live in `~/audacefi/bot15m/user_data/config.json` on the VM and must cover every lane's `BOT_PAIR`. |

**The API key.** `start.sh`, `read-state.sh` and `check.sh` read `AUDACEFI_API_KEY` from
`~/audacefi/secrets/audacefi.env` (owner-only) when that file exists, and otherwise ask
for it at a hidden prompt. The key is never passed on a command line, logged, or
committed; `.env` files are ignored by this repo.

**Lanes.** A lane is one token: one gateway and one forwarder, unchanged from the
single-token run, with everything under `~/audacefi/state/<season>/lanes/<SYMBOL>/`
(`operator-config.json`, `journal/`, `state/`, `forwarder.json`, `gateway.log`,
`forwarder.log`). Lanes share the wallet and nothing else. An entry spends the lane's
share of the USDC on hand at that moment, so later entries are smaller. A lane that halts
does not stop the others, and keeps any position it holds until someone acts.
