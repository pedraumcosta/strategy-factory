#!/bin/bash
# Read-only record of the server's view, run by the account owner: the account, the
# season state (wallet, placement, discipline), the allowlist and the bench, saved to a
# timestamped folder. Touches neither the journal nor the live config. The API key is
# typed at a hidden prompt and never written.
set -u; H=$HOME/audacefi; . $H/season.env; OUT=$H/state/$SEASON/reads/$(date -u +%Y%m%dT%H%M%SZ)
# The key comes from secrets/audacefi.env when that file exists (owner-only, placed there
# by the owner's decision on 2026-12-07); otherwise it is typed at a hidden prompt.
[ -f $H/secrets/audacefi.env ] && { set -a; . $H/secrets/audacefi.env; set +a; }
[ -n "${AUDACEFI_API_KEY:-}" ] || { read -r -s -p "AudaceFi API key: " AUDACEFI_API_KEY; echo; }
export AUDACEFI_API_KEY
[ -n "$AUDACEFI_API_KEY" ] || { echo "no key typed"; exit 1; }
mkdir -p $OUT && chmod 700 $OUT
node $H/tools/direct/preflight.mjs --kit $H/kit/dist --out $OUT > $OUT/preflight.log 2>&1; echo "preflight exit=$? -> $OUT"
unset AUDACEFI_API_KEY
python3 - "$OUT" <<'PY'
import json, sys
s = json.load(open(sys.argv[1] + "/state.raw.json")); m = json.load(open(sys.argv[1] + "/me.raw.json"))
w, p, d = s.get("wallet", {}), (s.get("placement") or {}).get("entry") or {}, (s.get("discipline") or {}).get("entry") or {}
print("wallet   :", [(h.get("symbol"), h.get("amount")) for h in w.get("holdings", [])], "swaps", w.get("swapCount"), "value", (w.get("lastLpv") or {}).get("lpvUsdc"))
print("placement:", {k: p.get(k) for k in ("division", "rank", "totalInDivision", "seasonPerfPct", "mddPct", "swapCount")})
print("today    :", d.get("today")); print("cooldown :", d.get("cooldown")); print("levers   :", d.get("levers"))
print("account  :", {k: (m.get("account") or {}).get(k) for k in ("status", "dqCount")})
PY
