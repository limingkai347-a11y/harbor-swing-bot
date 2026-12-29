"""Entrypoint for the make.fun predicted-crypto-week-02 draft.

Modes:
  python3 main.py --dry-run     Synthetic data, no network, no orders.
                                This is the default and the only mode that
                                runs without explicit owner confirmation.
  python3 main.py --once        One live rebalance against predicted.gg
                                paper markets. Requires ALL of:
                                  CT_API_KEY   (owner-provided, env only)
                                  COMMIT8      (first 8 chars of the entered
                                                repo commit; race orders must
                                                be tagged mf1.<commit8>.<n>)
                                  CONFIRM_LIVE=1
  python3 main.py --loop        Repeat --once every 4 hours until the
                                race deadline. Same requirements.

Bounty deliverable note: the entered repository needs main.py (Python
3.13) or main.ts at its root, PREDICTED.json at the root, and the
entrypoint must copy PREDICTED.json to /output/PREDICTED.json when run
by the grader. That copy is done below whenever the file exists; the
grader sandbox has no network and no secrets, so live trading must be
driven by the owner running this bot during the race window.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import sys
import time

from predicted_client import PredictedClient, PredictedError
from price_feed import fetch_hourly_closes
from strategy import SYMBOLS, PortfolioState, plan_orders, target_weights

RACE_DEADLINE_UTC = "2027-01-04T21:54:00Z"  # = 2027-01-05 05:54 Asia/Shanghai
ORDER_COUNTER_FILE = ".order_counter.json"


def copy_bind_file() -> None:
    """Grader deliverable: copy PREDICTED.json to /output/ if present."""
    if os.path.exists("PREDICTED.json"):
        os.makedirs("/output", exist_ok=True)
        shutil.copyfile("PREDICTED.json", "/output/PREDICTED.json")
        print("copied PREDICTED.json to /output/PREDICTED.json")
    else:
        print("PREDICTED.json not present yet (owner binding step pending)")


def synthetic_closes(seed: float, drift: float, hours: int = 200) -> list[float]:
    return [
        seed * math.exp(drift * i) * (1 + 0.01 * math.sin(i / 9.0))
        for i in range(hours)
    ]


def dry_run() -> int:
    closes = {
        "BTC-USD": synthetic_closes(90000, 0.0006),    # uptrend
        "ETH-USD": synthetic_closes(3000, -0.0004),     # downtrend
        "SOL-USD": synthetic_closes(180, 0.0002),       # mild uptrend
    }
    state = PortfolioState(equity=100_000, peak_equity=100_000, position_values={})
    weights = target_weights(closes, state)
    orders = plan_orders(weights, state)
    print("DRY RUN (synthetic data, no network, no orders placed)")
    print("target weights:", {k: round(v, 4) for k, v in weights.items()})
    for order in orders:
        print(f"  would {order.side} {order.symbol} notional ${order.notional_usd:,.2f}")
    if not orders:
        print("  no orders planned")
    return 0


def next_order_number() -> int:
    try:
        with open(ORDER_COUNTER_FILE) as fh:
            n = int(json.load(fh)["n"])
    except (OSError, ValueError, KeyError):
        n = 0
    n += 1
    with open(ORDER_COUNTER_FILE, "w") as fh:
        json.dump({"n": n}, fh)
    return n


def parse_equity(account: dict) -> float:
    # Response shape not fully verified; accept common field names and
    # fail loudly rather than guessing a number to size orders from.
    for key in ("equity", "equity_usd", "account_equity", "net_liquidation"):
        if key in account:
            return float(account[key])
    raise PredictedError(f"cannot find equity in /v1/account response: {sorted(account)}")


def parse_position_values(positions_payload: dict, closes: dict) -> dict:
    """Map /v1/positions to {symbol: USD value}. Shape unverified: handle
    a list under 'positions' with symbol + qty/quantity fields, valued at
    the latest feed close. Anything else raises instead of guessing."""
    rows = positions_payload.get("positions")
    if not isinstance(rows, list):
        raise PredictedError("unexpected /v1/positions shape; inspect it manually first")
    values: dict[str, float] = {}
    for row in rows:
        symbol = row.get("symbol")
        if symbol not in SYMBOLS:
            continue  # bounty requires crypto fills only; ignore/flag others
        qty = float(row.get("qty", row.get("quantity", 0)))
        values[symbol] = qty * closes[symbol][-1]
    return values


def live_once() -> int:
    if os.environ.get("CONFIRM_LIVE") != "1":
        print("Refusing live mode: set CONFIRM_LIVE=1 only with owner approval.")
        return 2
    commit8 = os.environ.get("COMMIT8", "")
    if len(commit8) != 8:
        print("Refusing live mode: COMMIT8 must be the entered commit's first 8 chars "
              "(race orders are tagged mf1.<commit8>.<n>).")
        return 2

    client = PredictedClient()  # raises if CT_API_KEY missing
    closes = {s: fetch_hourly_closes(s) for s in SYMBOLS}
    equity = parse_equity(client.get_account())
    peak = max(equity, float(os.environ.get("PEAK_EQUITY", equity)))
    state = PortfolioState(
        equity=equity,
        peak_equity=peak,
        position_values=parse_position_values(client.get_positions(), closes),
    )
    weights = target_weights(closes, state)
    orders = plan_orders(weights, state)
    print(f"equity ${equity:,.2f} drawdown {state.drawdown:.2%} "
          f"weights {{ {', '.join(f'{k}={v:.3f}' for k, v in weights.items())} }}")
    for order in orders:
        client_order_id = f"mf1.{commit8}.{next_order_number()}"
        result = client.place_market_order(
            client_order_id=client_order_id,
            symbol=order.symbol,
            side=order.side,
            notional_usd=order.notional_usd,
        )
        print(f"placed {client_order_id}: {order.side} {order.symbol} "
              f"${order.notional_usd:,.2f} -> {json.dumps(result)[:300]}")
    if not orders:
        print("no rebalance needed this cycle")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="synthetic, offline (default)")
    group.add_argument("--once", action="store_true", help="one live paper rebalance")
    group.add_argument("--loop", action="store_true", help="live rebalance every 4 hours")
    args = parser.parse_args()

    copy_bind_file()
    if args.once:
        return live_once()
    if args.loop:
        while True:
            rc = live_once()
            if rc != 0:
                return rc
            print("sleeping 4h until next rebalance (deadline " + RACE_DEADLINE_UTC + ")")
            time.sleep(4 * 3600)
    return dry_run()


if __name__ == "__main__":
    sys.exit(main())
