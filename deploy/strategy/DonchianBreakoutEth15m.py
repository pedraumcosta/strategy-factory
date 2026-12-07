# =========================================================================
# LEAGUE EXERCISER — NOT A CANDIDATE. This is DonchianBreakout17 (KILLED at
# HG2, 2026-09-30) moved to 15-minute candles on one pair, chosen for trade
# count alone, to exercise the AudaceFi execution seam during Season 5.
# It claims no edge and was never validated at this horizon.
# DRY-RUN ONLY; it must never be pointed at real money.
# Registered in the Strategy Factory Plan §17 topic 17 (2026-12-07).
# =========================================================================
# DonchianBreakoutEth15m — the same frozen rule and constants:
# enter on close > prior 10-bar high, exit on close < prior 5-bar low
# or the -10% stoploss. Long-only. No tunable inputs; no hyperopt.
# The bot that runs it is configured for ETH/USDT only.

from pandas import DataFrame

from freqtrade.strategy import IStrategy


class DonchianBreakoutEth15m(IStrategy):
    INTERFACE_VERSION = 3

    timeframe = "15m"
    can_short = False

    # Exits are rule-based (5-bar-low channel + stoploss); the ROI ladder
    # must never trigger, per prereg.
    minimal_roi = {"0": 10}
    stoploss = -0.10

    # Frozen parameters — plain constants, per prereg (no Parameter objects).
    ENTRY_CHANNEL_BARS = 10
    EXIT_CHANNEL_BARS = 5
    SHIFT_PERIODS = 1  # channels use prior completed bars only

    # Longest lookback: 10-bar channel + 1-bar shift.
    startup_candle_count = ENTRY_CHANNEL_BARS + SHIFT_PERIODS

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        # shift(1) excludes the current bar: the channel is the high/low of
        # the N *prior completed* 15-minute bars (shift_periods = 1). Positive
        # shift only — no future data enters any row.
        dataframe["donchian_upper"] = (
            dataframe["high"]
            .rolling(self.ENTRY_CHANNEL_BARS)
            .max()
            .shift(self.SHIFT_PERIODS)
        )
        dataframe["donchian_lower"] = (
            dataframe["low"]
            .rolling(self.EXIT_CHANNEL_BARS)
            .min()
            .shift(self.SHIFT_PERIODS)
        )
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[
            (
                (dataframe["close"] > dataframe["donchian_upper"])
                & (dataframe["volume"] > 0)
            ),
            "enter_long",
        ] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[
            (
                (dataframe["close"] < dataframe["donchian_lower"])
                & (dataframe["volume"] > 0)
            ),
            "exit_long",
        ] = 1
        return dataframe
