#!/usr/bin/env python3
"""Write operator-config.json from profile.candidate.json (+ allowlist.raw.json when present).
No secrets. The kit accepts at most 64 mappings, so only USDC and the traded asset are kept."""
import json, os, sys, datetime as d
from pathlib import Path
H = Path.home() / "audacefi"; S5 = H / "state" / os.environ["SEASON"]      # SEASON: season.env, exported by the caller
ASSET = "7vfCXTUXx5WJV5JADk17DUJ4ksgau7utNKj4b963voxs"      # ETH (Wormhole), 8 decimals
c = json.loads((S5 / "profile.candidate.json").read_text()); p = c["profile"]
symbol, note = "ETH", "symbol assumed: no allowlist saved yet"
al = S5 / "allowlist.raw.json"
if al.exists():
    a = json.loads(al.read_text())
    t = next((t for t in a.get("tokens", []) if t.get("mint") == ASSET), None)
    note = (f"allowlist season {a.get('seasonId')} frozen={a.get('allowlistFrozen')}: " +
            (f"symbol={t.get('symbol')} eligible={t.get('eligible')} exempt={t.get('exempt')}" if t else "ETH mint NOT LISTED"))
    if t and t.get("symbol"): symbol = str(t["symbol"]).upper()
    if "--require-eligible" in sys.argv and not (t and t.get("eligible") and not t.get("exempt")):
        sys.exit("REFUSED: ETH is not eligible on this season's list yet (" + note + ")")
elif "--require-eligible" in sys.argv:
    sys.exit("REFUSED: no allowlist saved")
ms = lambda s: int(d.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)
p["mappings"] = [m for m in p["mappings"] if m["mainnet"] in (p["usdcMainnet"], ASSET)]
assert len(p["mappings"]) == 2, "USDC or ETH mapping missing"
p["apiApproval"]["validFromMs"], p["apiApproval"]["expiresAtMs"] = ms(c["season"]["startsAt"]), ms(c["season"]["endsAt"])
cfg = {"kit": str(H / "kit/dist/index.js"), "rpcEndpoint": "https://api.devnet.solana.com", "actor": "trading_bot",
       "category": c["category"], "seasonId": c["season"]["id"], "playerPublicKey": c["wallet"]["address"],
       "keypairPath": str(H / "secrets/audacefi-devnet.json"),
       "journalDirectory": str(S5 / "journal"), "stateDirectory": str(S5 / "state"), "port": 8787,
       # one entry = 50% of the wallet (~5,000 USDC; Seasons 5 and 7 ran 10%); cap 7.5 ETH per entry = 5,000 USDC
       # at half the 2026-12-05 price. Keep maxEntryBps equal to AUDACEFI_TARGET_BPS in start.sh.
       "pair": {"symbol": symbol, "assetMint": ASSET, "maxEntryBps": 5000, "maxPositionRaw": "750000000", "exitAttempts": 2},
       # 120 slots = 40 round trips; budgets: 40 x 5,000 USDC in, 40 x 2 x 7.5 ETH out
       "journalPolicy": {"maxOperations": 120, "inputBudgets": {p["usdcMainnet"]: "200000000000", ASSET: "60000000000"}},
       "profile": p}
(S5 / "operator-config.json").write_text(json.dumps(cfg, indent=1) + "\n")
print("wrote operator-config.json;", note)
print("SYMBOL=" + symbol)
