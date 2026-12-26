#!/usr/bin/env python3
"""Write one lane's operator-config.json from profile.candidate.json and allowlist.raw.json.

    make-config.py SYMBOL BOT_PAIR BPS PORT [--require-eligible]

A lane is one token: its own gateway (PORT), journal and state under
state/$SEASON/lanes/SYMBOL/. No secrets. The kit accepts at most 64 mappings, so only USDC
and the lane's token are kept. The lane's limits (position cap, journal budgets) are computed
once, from the wallet's USDC and the bot pair's Binance price, and kept for the season once
the lane has started (the journal refuses a changed policy)."""
import json, math, os, re, sys, urllib.request, datetime as d
from pathlib import Path

args = [a for a in sys.argv[1:] if not a.startswith("--")]
if len(args) != 4: sys.exit(__doc__)
SYM, PAIR, BPS, PORT = args[0].upper(), args[1], int(args[2]), int(args[3])
if not re.fullmatch(r"[A-Z0-9]{1,16}", SYM) or SYM == "USDC": sys.exit(f"REFUSED: not a lane symbol: {SYM!r}")
if not 1 <= BPS <= 10_000: sys.exit("REFUSED: BPS must be 1..10000")
require = "--require-eligible" in sys.argv
H = Path.home() / "audacefi"; S = H / "state" / os.environ["SEASON"]; LD = S / "lanes" / SYM
c = json.loads((S / "profile.candidate.json").read_text()); p = c["profile"]

al = S / "allowlist.raw.json"
if not al.exists(): sys.exit("REFUSED: no allowlist saved")
a = json.loads(al.read_text())
t = next((t for t in a.get("tokens", []) if str(t.get("symbol", "")).upper() == SYM), None)
note = (f"allowlist season {a.get('seasonId')} frozen={a.get('allowlistFrozen')}: " +
        (f"symbol={t.get('symbol')} eligible={t.get('eligible')} exempt={t.get('exempt')}" if t else f"{SYM} NOT LISTED"))
if not t: sys.exit(f"REFUSED: {note}")
if require and a.get("seasonId") != c["season"]["id"]:
    sys.exit(f"REFUSED: the allowlist is another season's ({note})")
if require and not (t.get("eligible") and not t.get("exempt")):
    sys.exit(f"REFUSED: {SYM} is not eligible on this season's list ({note})")
ASSET = t["mint"]
maps = [m for m in p["mappings"] if m["mainnet"] in (p["usdcMainnet"], ASSET)]
if len(maps) != 2: sys.exit(f"REFUSED: USDC or {SYM} mapping missing from the profile")
dec = next(m["decimals"] for m in maps if m["mainnet"] == ASSET)
p["mappings"] = maps
ms = lambda s: int(d.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)
p["apiApproval"]["validFromMs"], p["apiApproval"]["expiresAtMs"] = ms(c["season"]["startsAt"]), ms(c["season"]["endsAt"])

old = LD / "operator-config.json"
kept = None
if (LD / "forwarder.json").exists() and old.exists():       # the lane has run this season: its limits are fixed
    o = json.loads(old.read_text())
    if o.get("seasonId") == c["season"]["id"] and o["pair"]["assetMint"] == ASSET and o["pair"]["maxEntryBps"] == BPS:
        kept = (o["pair"]["maxPositionRaw"], o["journalPolicy"])
    else:
        sys.exit(f"REFUSED: lane {SYM} has run this season with other settings; its journal would refuse the change")
if kept:
    cap_raw, policy = kept; how = "limits kept from this season's config"
else:
    usdc = 10_000.0
    try:
        st = json.loads((S / "state.raw.json").read_text())
        usdc = next(float(h["amount"]) for h in st["wallet"]["holdings"] if h.get("symbol") == "USDC") or usdc
    except Exception: pass
    with urllib.request.urlopen("https://api.binance.com/api/v3/ticker/price?symbol=" + PAIR.replace("/", ""), timeout=10) as r:
        price = float(json.load(r)["price"])
    if not price > 0: sys.exit("REFUSED: no price for " + PAIR)
    entry = usdc * BPS / 10_000
    up = lambda x: (lambda m: math.ceil(x / m) * m)(10 ** (math.floor(math.log10(x)) - 1))   # up to 2 significant digits
    cap = int(up(2 * entry / price * 10 ** dec))             # one entry at half today's price
    budget_usdc = int(up(40 * entry)) * 10 ** 6              # 40 round trips
    budget_asset = 80 * cap                                  # 40 x 2 exit attempts x the cap
    if budget_asset > min(10 ** (12 + dec), 999_999_999_999_999): sys.exit(f"REFUSED: {SYM} exit budget exceeds the kit's cap")
    cap_raw = str(cap)
    policy = {"maxOperations": 120, "inputBudgets": {p["usdcMainnet"]: str(budget_usdc), ASSET: str(budget_asset)}}
    how = f"limits computed: wallet {usdc:.2f} USDC, {PAIR} {price:g}, entry {entry:.2f} USDC, cap {cap / 10 ** dec:g} {SYM}"

LD.mkdir(parents=True, exist_ok=True); LD.chmod(0o700)
cfg = {"kit": str(H / "kit/dist/index.js"), "rpcEndpoint": "https://api.devnet.solana.com", "actor": "trading_bot",
       "category": c["category"], "seasonId": c["season"]["id"], "playerPublicKey": c["wallet"]["address"],
       "keypairPath": str(H / "secrets/audacefi-devnet.json"),
       "journalDirectory": str(LD / "journal"), "stateDirectory": str(LD / "state"), "port": PORT,
       # an entry spends BPS of the USDC on hand; keep maxEntryBps equal to the lane's AUDACEFI_TARGET_BPS
       "pair": {"symbol": SYM, "assetMint": ASSET, "maxEntryBps": BPS, "maxPositionRaw": cap_raw, "exitAttempts": 2},
       "journalPolicy": policy, "profile": p}
old.write_text(json.dumps(cfg, indent=1) + "\n")
print(f"lane {SYM}: wrote {old}; {note}; {how}")
