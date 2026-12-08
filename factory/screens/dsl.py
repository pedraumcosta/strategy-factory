"""The causal factor DSL — how an LLM stage (or a human) declares a
cross-sectional ranking factor the screen can run.

A factor is one expression over the data panels (close, volume, and —
where the data set carries it — funding), composed from a closed set of
primitives. Causality is enforced BY CONSTRUCTION, not by review:
every primitive maps the value at date t to a function of rows <= t
(trailing windows, positive lags, per-date cross-sectional transforms),
so the §20.10 rule — every feature reconstructible from data <= t, no
revision of past values — holds for anything the grammar accepts. The
validator is an AST whitelist: no attributes, no subscripts, no names
outside the registry, window/lag arguments must be positive int literals.
A negative shift is not "forbidden" here the way S4's regex forbids it in
strategy source — it is unwritable.

H3's factor, for scale:  ts_ret(close, 40) / ts_std(ts_ret(close, 1), 40)

The causal-EMD pair (Plan §17.4) lives in the same contract: ts_emd_trend /
ts_emd_noise recompute the decomposition per bar on the trailing window and
keep only the newest value (factory/screens/cemd.py) — prefix-invariant,
proven in tests/test_cemd.py, minimum window MIN_EMD_WINDOW.
"""

from __future__ import annotations

import ast
import re

# funding at date t = the day's 8h funding events, all settled before the
# daily close at t — so referencing it is causal under the same rule as close
PANELS = ("close", "volume", "funding")
# second argument: trailing window / lag length, int literal in [1, MAX_WINDOW]
WINDOW_FUNCS = ("ts_ret", "ts_mean", "ts_std", "ts_min", "ts_max",
                "ts_sum", "ts_lag", "ts_ewma", "ts_emd_trend", "ts_emd_noise")
UNARY_FUNCS = ("cs_rank", "cs_zscore", "log", "abs", "sign")
# Plan §17 topic 28: a market-level gate needs to name an asset and to
# switch a factor off. asset(panel, SYM) is one named asset's series
# broadcast across the universe's columns (a REFERENCE: it may sit outside
# the card's universe and never joins the ranked cross-section);
# where_pos(x, s) is x where s > 0, no value elsewhere. Both map the value
# at t to rows at t, so the causality contract is untouched.
ASSET_FUNC = "asset"
GATE_FUNC = "where_pos"
_SYMBOL = re.compile(r"[A-Z][A-Z0-9]*\Z")
MAX_WINDOW = 365
# causal-EMD features (Plan §17.4): per-bar sifting needs room to find
# oscillatory modes — a smaller window is numerology, so it does not parse
EMD_FUNCS = ("ts_emd_trend", "ts_emd_noise")
MIN_EMD_WINDOW = 64
MAX_EXPR_LEN = 400
_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div)


class FactorExprError(ValueError):
    pass


def validate(expr: str) -> ast.Expression:
    """Parse and whitelist-check; raises FactorExprError with the reason."""
    if not isinstance(expr, str) or not expr.strip():
        raise FactorExprError("empty factor expression")
    if len(expr) > MAX_EXPR_LEN:
        raise FactorExprError(f"expression longer than {MAX_EXPR_LEN} chars")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        raise FactorExprError(f"does not parse: {e}") from None

    uses_panel = False

    def check(node: ast.AST) -> None:
        nonlocal uses_panel
        if isinstance(node, ast.Expression):
            check(node.body)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, _BINOPS):
            check(node.left)
            check(node.right)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            check(node.operand)
        elif isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise FactorExprError(f"literal {node.value!r} is not a number")
        elif isinstance(node, ast.Name):
            if node.id not in PANELS:
                raise FactorExprError(
                    f"name {node.id!r} is not a panel {PANELS}")
            uses_panel = True
        elif isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                raise FactorExprError("only plain calls to registry functions")
            fn = node.func.id
            if node.keywords:
                raise FactorExprError(f"{fn}: keyword arguments not allowed")
            if fn in WINDOW_FUNCS:
                if len(node.args) != 2:
                    raise FactorExprError(f"{fn} takes (series, window)")
                check(node.args[0])
                w = node.args[1]
                lo = MIN_EMD_WINDOW if fn in EMD_FUNCS else 1
                if (not isinstance(w, ast.Constant)
                        or isinstance(w.value, bool)
                        or not isinstance(w.value, int)
                        or not lo <= w.value <= MAX_WINDOW):
                    raise FactorExprError(
                        f"{fn}: window must be an int literal in "
                        f"[{lo}, {MAX_WINDOW}] — causality lives here")
            elif fn in UNARY_FUNCS:
                if len(node.args) != 1:
                    raise FactorExprError(f"{fn} takes one argument")
                check(node.args[0])
            elif fn == ASSET_FUNC:
                if len(node.args) != 2:
                    raise FactorExprError("asset takes (panel, SYMBOL)")
                p, sym = node.args
                if not (isinstance(p, ast.Name) and p.id in PANELS):
                    raise FactorExprError(
                        f"asset: first argument must be a bare panel {PANELS}")
                if not (isinstance(sym, ast.Name) and sym.id not in PANELS
                        and _SYMBOL.match(sym.id)):
                    raise FactorExprError(
                        "asset: second argument must be a bare upper-case "
                        "symbol, e.g. asset(close, BTC)")
                uses_panel = True
            elif fn == GATE_FUNC:
                if len(node.args) != 2:
                    raise FactorExprError("where_pos takes (x, signal)")
                check(node.args[0])
                check(node.args[1])
            else:
                raise FactorExprError(
                    f"unknown function {fn!r}; allowed: "
                    f"{WINDOW_FUNCS + UNARY_FUNCS + (ASSET_FUNC, GATE_FUNC)}")
        else:
            raise FactorExprError(
                f"{type(node).__name__} is not part of the factor grammar")

    check(tree)
    if not uses_panel:
        raise FactorExprError("expression references no price panel")
    return tree


def _asset_calls(tree: ast.AST):
    return [n for n in ast.walk(tree)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
            and n.func.id == ASSET_FUNC]


def referenced_assets(expr: str) -> set[str]:
    """Symbols the expression names through asset(panel, SYM)."""
    return {n.args[1].id for n in _asset_calls(validate(expr))}


class _AssetArgs(ast.NodeTransformer):
    """asset(close, BTC) -> asset('close', 'BTC'): the symbol is a name in
    the grammar and a lookup key at evaluation."""

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == ASSET_FUNC:
            node.args = [ast.Constant(a.id) for a in node.args]
        return node


def _cemd():
    from factory.screens import cemd  # heavy import kept local
    return cemd


def evaluate(expr: str, panels: dict, refs: dict | None = None):
    """Validated evaluation -> wide DataFrame (date x asset), inf -> NaN.
    `refs` carries the same panels for assets the expression names through
    asset() that are not columns of `panels` — reference series only."""
    import numpy as np
    import pandas as pd  # noqa: F401  (heavy import kept local)

    tree = validate(expr)
    used = {n.id for n in ast.walk(tree)
            if isinstance(n, ast.Name) and n.id in PANELS}

    def asset(panel: str, sym: str):
        base = panels[panel]
        if sym in base.columns:
            col = base[sym]
        elif refs and refs.get(panel) is not None and sym in refs[panel].columns:
            col = refs[panel][sym].reindex(base.index)
        else:
            raise FactorExprError(
                f"asset({panel}, {sym}): {sym} is neither in this universe "
                "nor loaded as a reference series")
        return pd.DataFrame({c: col for c in base.columns}, index=base.index)

    tree = _AssetArgs().visit(tree)
    absent = sorted(p for p in used if panels.get(p) is None)
    if absent:
        raise FactorExprError(
            f"panel(s) {absent} not present in this data set — the expression "
            "is grammatical but this universe/data_dir does not carry the data")
    ns = {
        "close": panels["close"],
        "volume": panels.get("volume"),
        "funding": panels.get("funding"),
        "ts_ret": lambda x, n: x.pct_change(n),
        "ts_mean": lambda x, n: x.rolling(n).mean(),
        "ts_std": lambda x, n: x.rolling(n).std(),
        "ts_min": lambda x, n: x.rolling(n).min(),
        "ts_max": lambda x, n: x.rolling(n).max(),
        "ts_sum": lambda x, n: x.rolling(n).sum(),
        "ts_lag": lambda x, n: x.shift(n),
        # Plan §17 topic 15: EWMA with pandas span semantics (A = 2/(n+1) —
        # the convention Carver's Appendix B itself cites); min_periods = n
        # keeps the rolling primitives' no-value-before-n contract
        "ts_ewma": lambda x, n: x.ewm(span=n, min_periods=n, adjust=True).mean(),
        "ts_emd_trend": lambda x, n: _cemd().rolling(x, n, "trend"),
        "ts_emd_noise": lambda x, n: _cemd().rolling(x, n, "noise"),
        "cs_rank": lambda x: x.rank(axis=1, pct=True),
        "cs_zscore": lambda x: (x.sub(x.mean(axis=1), axis=0)
                                .div(x.std(axis=1), axis=0)),
        "log": np.log,
        "abs": np.abs,
        "sign": np.sign,
        ASSET_FUNC: asset,
        GATE_FUNC: lambda x, s: x.where(s > 0),
    }
    out = eval(compile(ast.fix_missing_locations(tree), "<factor>", "eval"),
               {"__builtins__": {}}, ns)
    return out.replace([np.inf, -np.inf], np.nan)


def validate_for_universe(expr: str, desc) -> ast.Expression:
    """validate() plus the universe's own panel registry (Plan §17 topic 16):
    a referenced panel must exist in the universe, and a panel that is not
    level-safe (back-adjusted futures prices: returns meaningful, levels
    not) may appear ONLY as the direct first argument of ts_ret."""
    tree = validate(expr)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Name) and node.id in PANELS
                and node.id not in desc.panels):
            raise FactorExprError(
                f"panel {node.id!r} is not carried by universe "
                f"{desc.name!r} ({sorted(desc.panels)})")
    unsafe = {p for p, s in desc.panels.items() if not s.level_safe}
    if unsafe:
        ok = set()
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "ts_ret" and node.args
                    and isinstance(node.args[0], ast.Name)):
                ok.add(id(node.args[0]))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Name) and node.id in unsafe
                    and id(node) not in ok):
                raise FactorExprError(
                    f"panel {node.id!r} is not level-safe in universe "
                    f"{desc.name!r} — usable only as ts_ret({node.id}, n)")
    return tree
