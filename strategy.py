"""Conservative spot-only trend strategy for the predicted.gg paper race.

Design goals (driven by the bounty scoring: annualized MPPM gamma=10,
which heavily penalizes large swings, and paid places require MPPM > 0):
- Long-only spot BTC/ETH/SOL. No leverage, no perps, no shorting.
- Trade only with the hourly trend (fast EMA above slow EMA).
- Scale exposure down when realized volatility is high.
- Cap total exposure well below the venue's 25%-per-order size cap.
- Portfolio drawdown circuit breakers: halve at -3%, go flat at -5%.

This module is pure logic: it takes price history and current positions
and returns target weights. It never touches the network or any key.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

SYMBOLS = ("BTC-USD", "ETH-USD", "SOL-USD")


@dataclass
class StrategyConfig:
    fast_ema: int = 20            # hours
    slow_ema: int = 50            # hours
    vol_window: int = 72          # hours of log returns
    target_annual_vol: float = 0.35
    max_total_exposure: float = 0.30   # fraction of equity, all assets
    max_asset_exposure: float = 0.12   # fraction of equity, per asset
    min_rebalance_delta: float = 0.02  # ignore target changes below 2% of equity
    drawdown_halve: float = 0.03
    drawdown_flat: float = 0.05


@dataclass
class PortfolioState:
    equity: float
    peak_equity: float
    # symbol -> current market value in USD (long spot only, >= 0)
    position_values: dict = field(default_factory=dict)

    @property
    def drawdown(self) -> float:
        if self.peak_equity <= 0:
            return 0.0
        return max(0.0, 1.0 - self.equity / self.peak_equity)


def ema(values: list[float], period: int) -> float:
    if not values:
        raise ValueError("ema needs at least one value")
    k = 2.0 / (period + 1)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1.0 - k)
    return out


def realized_annual_vol(closes: list[float], window: int) -> float:
    """Annualized vol from hourly closes (crypto trades 24/7: 8760 h/yr)."""
    tail = closes[-(window + 1):]
    if len(tail) < 3:
        return 0.0
    rets = [math.log(tail[i] / tail[i - 1]) for i in range(1, len(tail))]
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(8760.0)


def trend_strength(closes: list[float], cfg: StrategyConfig) -> float:
    """0.0 = no long trend, up to 1.0 = strong uptrend.

    Requires fast EMA > slow EMA and price above slow EMA; strength
    scales with the EMA gap relative to price, capped at a 2% gap.
    """
    if len(closes) < cfg.slow_ema:
        return 0.0
    fast = ema(closes, cfg.fast_ema)
    slow = ema(closes, cfg.slow_ema)
    price = closes[-1]
    if fast <= slow or price <= slow:
        return 0.0
    gap = (fast - slow) / slow
    return min(1.0, gap / 0.02)


def target_weights(
    closes_by_symbol: dict[str, list[float]],
    state: PortfolioState,
    cfg: StrategyConfig | None = None,
) -> dict[str, float]:
    """Return {symbol: target fraction of equity} for long spot holdings."""
    cfg = cfg or StrategyConfig()
    weights = {s: 0.0 for s in SYMBOLS}

    # Circuit breakers first: capital preservation beats participation.
    if state.drawdown >= cfg.drawdown_flat:
        return weights
    risk_scale = 0.5 if state.drawdown >= cfg.drawdown_halve else 1.0

    raw: dict[str, float] = {}
    for symbol in SYMBOLS:
        closes = closes_by_symbol.get(symbol) or []
        strength = trend_strength(closes, cfg)
        if strength <= 0:
            continue
        vol = realized_annual_vol(closes, cfg.vol_window)
        vol_scale = 1.0 if vol <= 0 else min(1.0, cfg.target_annual_vol / vol)
        raw[symbol] = strength * vol_scale

    total_raw = sum(raw.values())
    if total_raw <= 0:
        return weights

    budget = cfg.max_total_exposure * risk_scale
    for symbol, score in raw.items():
        w = budget * (score / total_raw)
        weights[symbol] = min(w, cfg.max_asset_exposure * risk_scale)
    return weights


@dataclass
class PlannedOrder:
    symbol: str
    side: str            # "buy" | "sell"
    notional_usd: float  # paper USD amount to trade


def plan_orders(
    weights: dict[str, float],
    state: PortfolioState,
    cfg: StrategyConfig | None = None,
) -> list[PlannedOrder]:
    """Turn target weights into rebalance orders, skipping tiny deltas.

    Sells are planned before buys so a rotation never needs margin.
    A full exit (target 0 with a position held) always trades, even if
    small, so the drawdown breaker can actually flatten the book.
    """
    cfg = cfg or StrategyConfig()
    sells: list[PlannedOrder] = []
    buys: list[PlannedOrder] = []
    for symbol in SYMBOLS:
        target_value = weights.get(symbol, 0.0) * state.equity
        current_value = state.position_values.get(symbol, 0.0)
        delta = target_value - current_value
        if abs(delta) < cfg.min_rebalance_delta * state.equity:
            if not (target_value == 0.0 and current_value > 0):
                continue
        if delta > 0:
            buys.append(PlannedOrder(symbol, "buy", round(delta, 2)))
        elif delta < 0:
            sells.append(PlannedOrder(symbol, "sell", round(-delta, 2)))
    return sells + buys
