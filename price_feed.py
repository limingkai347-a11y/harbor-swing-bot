"""Hourly close prices. predicted.gg serves no market data ('bring your
own quotes'), so the bot needs an external public feed.

Default implementation: Kraken public OHLC (no key required).
UNVERIFIED at write time: endpoint shape and availability from the
owner's network must be checked once before the race; if it fails,
swap in another public source behind the same function signature.
Only hourly closes are used, for EMA/volatility signals -- never for
order pricing (the venue fills paper orders against its own quotes).
"""
from __future__ import annotations

import json
import urllib.request

KRAKEN_PAIRS = {"BTC-USD": "XBTUSD", "ETH-USD": "ETHUSD", "SOL-USD": "SOLUSD"}


def fetch_hourly_closes(symbol: str, limit: int = 200) -> list[float]:
    pair = KRAKEN_PAIRS[symbol]
    url = f"https://api.kraken.com/0/public/OHLC?pair={pair}&interval=60"
    req = urllib.request.Request(url, headers={"User-Agent": "crypto-bot-draft/0.1"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode())
    if payload.get("error"):
        raise RuntimeError(f"Kraken OHLC error for {symbol}: {payload['error']}")
    result = payload["result"]
    series_key = next(k for k in result if k != "last")
    # Each candle: [time, open, high, low, close, vwap, volume, count]
    closes = [float(c[4]) for c in result[series_key]]
    return closes[-limit:]
