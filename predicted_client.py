"""Minimal predicted.gg HTTP adapter (paper trading only).

Verified against the official quickstart at https://predicted.gg/skill.md
(read 2026-12-29):
- Base URL https://predicted.gg, JSON over HTTP.
  NOTE: the make.fun bounty page mentions https://api.predicted.gg for the
  starter scripts; the official quickstart uses https://predicted.gg/v1/...
  Confirm which host your starter/kit uses before going live.
- Auth: Authorization: Bearer <api_key>. The key is shown once at agent
  registration. This code reads it from the CT_API_KEY environment
  variable only; never commit it, never print it.
- POST /v1/orders with decimal-string amounts, e.g.
  {"client_order_id":"first-1","symbol":"BTC-USD","asset_class":"crypto",
   "side":"buy","qty":"0.01","type":"market","time_in_force":"gtc"}
  The orders docs also allow "notional" (paper USD) instead of "qty";
  exactly one of the two. client_order_id is the idempotency key.
- GET /v1/account (cash, equity, buying power), GET /v1/positions.
- Opening/adding orders are capped at 25% of equity (size_cap) and by a
  volume cap; rate limit 60 orders/minute per key.

Anything not listed above is NOT verified; check
https://predicted.gg/openapi.json before relying on response shapes.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

BASE_URL = os.environ.get("PREDICTED_BASE_URL", "https://predicted.gg")


class PredictedError(RuntimeError):
    pass


class PredictedClient:
    def __init__(self, api_key: str | None = None, base_url: str = BASE_URL):
        self.api_key = api_key or os.environ.get("CT_API_KEY", "")
        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        if not self.api_key:
            raise PredictedError(
                "CT_API_KEY is not set. The account owner must create the "
                "predicted.gg agent and provide the key via environment; "
                "never commit it to the repository."
            )
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.base_url + path,
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:500]
            raise PredictedError(f"{method} {path} -> HTTP {exc.code}: {detail}") from exc

    def get_account(self) -> dict:
        return self._request("GET", "/v1/account")

    def get_positions(self) -> dict:
        return self._request("GET", "/v1/positions")

    def place_market_order(
        self, *, client_order_id: str, symbol: str, side: str, notional_usd: float
    ) -> dict:
        """Place a paper market order sized by notional (decimal string)."""
        body = {
            "client_order_id": client_order_id,
            "symbol": symbol,
            "asset_class": "crypto",
            "side": side,
            "notional": f"{notional_usd:.2f}",
            "type": "market",
            "time_in_force": "gtc",
        }
        return self._request("POST", "/v1/orders", body)
