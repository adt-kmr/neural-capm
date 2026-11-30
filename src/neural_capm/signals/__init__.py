"""Trading-signal primitives ("when to buy") built on OHLCV data."""

from neural_capm.signals.technical import (
    compute_sma,
    detect_crossovers,
    volume_ratio,
    volume_ratio_time_of_day,
    trend_snapshot,
)

__all__ = ["compute_sma", "detect_crossovers", "volume_ratio", "volume_ratio_time_of_day", "trend_snapshot"]
