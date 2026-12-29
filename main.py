#!/usr/bin/env python3
"""Khawzerian — tiny-size favorite-harvest bot for predicted-predictions-week-01.

Strategy (original, deliberately small): MPPM at gamma=10 punishes variance
and drawdown far more than it rewards raw profit, and a paid place only needs
to beat the cash par floor (MPPM > 0). So this bot risks a sliver of equity
(~0.2%) across a dozen diversified binary contracts instead of concentrating
on one coin flip. It buys YES favorites priced in the 0.70-0.93 band when a
price is visible — the favorite-longshot bias documented in prediction
markets means longshots tend to be overpriced and favorites underpriced —
one contract per underlying market, 20 contracts each, fully cash-paid, no
leverage. Worst case every contract settles at $0 and the account loses
about two tenths of one percent; the daily splits stay near-flat either way.

Modes:
  python3 main.py           Sandbox entrypoint: copy PREDICTED.json from the
                            repository root (/bot) to /output/PREDICTED.json.
                            No network, no secrets, byte-identical output.
  python3 main.py --bind    Place the deterministic resting BTC-USD bind
                            order and write PREDICTED.json at the repo root.
  python3 main.py --live    Place the tagged race orders on predicted.gg.

Live/bind environment (never committed):
  CT_API_KEY            predicted.gg agent key
  RACE_COMMIT8          first 8 hex chars of the submitted commit (live)
  MAKEFUN_ACCOUNT_ID    make.fun account id (bind)
  PREDICTED_AGENT_ID    predicted.gg agent id, agt_... (bind)
  PREDICTED_AGENT_HANDLE  agent handle (bind, default khawzerian)
  PREDICTED_API_URL     API base (default https://api.predicted.gg)
  ORDERS                tagged orders to place (default 12)
  QTY                   contracts per order (default 20)
  START_N               first tag counter (default 1)
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

SLUG = "predicted-predictions-week-01"
API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
PRICE_FIELDS = ("last_price", "mark_price", "price", "best_ask", "ask", "mid_price", "close")


def sandbox_copy() -> int:
    bot_dir = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copyfile(bot_dir / "PREDICTED.json", output_dir / "PREDICTED.json")
    except OSError as exc:
        print(f"PREDICTED.json could not be copied from {bot_dir}: {exc}", file=sys.stderr)
        return 1
    return 0


def api(path: str, key: str, payload: dict | None = None) -> dict:
    req = urllib.request.Request(
        API + path,
        method="POST" if payload is not None else "GET",
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "khawzerian-prediction-bot/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def bind_nonce(account_id: str, agent_id: str) -> str:
    preimage = f"makefun predicted bind v1\n{SLUG}\n{account_id}\n{agent_id}".encode()
    encoded = base64.b32encode(hashlib.sha256(preimage).digest()).decode().rstrip("=").lower()
    return f"mf1:{encoded[:40]}"


def bind(key: str) -> int:
    account_id = os.environ["MAKEFUN_ACCOUNT_ID"]
    agent_id = os.environ["PREDICTED_AGENT_ID"]
    handle = os.environ.get("PREDICTED_AGENT_HANDLE", "khawzerian")
    nonce = bind_nonce(account_id, agent_id)
    accepted = api("/v1/orders", key, {
        "client_order_id": nonce,
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "qty": "0.0001",
        "limit_price": "1",
        "time_in_force": "gtc",
    })
    order, receipt = accepted.get("order"), accepted.get("receipt")
    if not isinstance(order, dict) or not isinstance(receipt, dict):
        print(f"unexpected bind response keys: {sorted(accepted)}", file=sys.stderr)
        return 1
    out = Path(__file__).resolve().parent / "PREDICTED.json"
    out.write_text(json.dumps({"handle": handle, "order": order, "receipt": receipt}, indent=2) + "\n")
    print(f"bind ok handle={handle} nonce={nonce} bytes={out.stat().st_size} -> {out}")
    return 0


def visible_price(inst: dict) -> float | None:
    for field in PRICE_FIELDS:
        raw = inst.get(field)
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        if 0.0 < value < 1.0:
            return value
    return None


END_FIELDS = ("end_date", "resolution_time", "resolves_at", "closes_at", "expiry", "expires_at")


def ends_too_soon(inst: dict) -> bool:
    """Skip contracts ending within 48h: once an outcome is proposed or
    disputed, opening orders freeze, and a near-term binary settling against
    us is exactly the left-tail jump gamma=10 punishes most. Contracts with
    no visible end field are kept (the open-status query already ran)."""
    from datetime import datetime, timedelta, timezone

    for field in END_FIELDS:
        raw = inst.get(field)
        if not raw:
            continue
        try:
            end = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        except ValueError:
            continue
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        return end < datetime.now(timezone.utc) + timedelta(hours=48)
    return False


def pick(instruments: list[dict], held: set[str], want: int) -> list[dict]:
    """Diversified YES favorites: one per underlying market, band 0.70-0.93."""
    yes = [i for i in instruments
           if "_YES." in str(i.get("symbol", "")) and i["symbol"] not in held
           and not ends_too_soon(i)]
    priced = [(visible_price(i), i) for i in yes]
    favorites = [(p, i) for p, i in priced if p is not None and 0.70 <= p <= 0.93]
    # Closest to 0.85 first: deep enough to be a favorite, still some upside.
    favorites.sort(key=lambda pair: abs(pair[0] - 0.85))
    chosen, markets = [], set()
    for _price, inst in favorites:
        market = inst["symbol"].split("_YES.")[0]
        if market in markets:
            continue
        markets.add(market)
        chosen.append(inst)
        if len(chosen) == want:
            return chosen
    # No usable prices (or too few favorites): stride across the open list so
    # the dozen orders still land in unrelated markets, never twice in one.
    if len(yes) > want:
        stride = max(1, len(yes) // want)
        pool = yes[::stride]
    else:
        pool = yes
    for inst in pool:
        market = inst["symbol"].split("_YES.")[0]
        if market in markets:
            continue
        markets.add(market)
        chosen.append(inst)
        if len(chosen) == want:
            break
    return chosen


def live(key: str) -> int:
    commit8 = os.environ.get("RACE_COMMIT8", "")
    if not re.fullmatch(r"[0-9a-f]{8}", commit8):
        print("RACE_COMMIT8 must be the first 8 hex chars of the submitted commit", file=sys.stderr)
        return 1
    want = int(os.environ.get("ORDERS", "12"))
    qty = os.environ.get("QTY", "20")
    start_n = int(os.environ.get("START_N", "1"))

    instruments = api("/v1/instruments?asset_class=prediction&resolution_status=open", key).get("items", [])
    positions = api("/v1/positions", key).get("items", [])
    held = {str(p.get("symbol", "")) for p in positions}
    chosen = pick(instruments, held, want)
    print(f"open={len(instruments)} held={len(held)} chosen={len(chosen)}")
    # A full race run needs at least 10 diversified contracts; a deliberate
    # small probe run (ORDERS=1, to inspect the first fill price before
    # committing the rest) only needs as many as it asked for.
    if len(chosen) < min(10, want):
        print("fewer diversified contracts available than requested; not trading", file=sys.stderr)
        return 1

    fills = 0
    for offset, inst in enumerate(chosen):
        tag = f"mf1.{commit8}.{start_n + offset}"
        try:
            accepted = api("/v1/orders", key, {
                "client_order_id": tag,
                "symbol": inst["symbol"],
                "asset_class": "prediction",
                "side": "buy",
                "type": "market",
                "qty": qty,
                "time_in_force": "gtc",
            })
        except urllib.error.HTTPError as exc:
            print(f"{tag} {inst['symbol']} REJECTED http={exc.code} {exc.read().decode(errors='replace')[:200]}")
            continue
        order = accepted.get("order", {})
        status = str(order.get("status", ""))
        filled = order.get("filled_qty") or order.get("filled") or ""
        price = order.get("avg_fill_price") or order.get("fill_price") or ""
        print(f"{tag} {inst['symbol']} status={status} filled={filled} price={price}")
        if status.lower() in {"filled", "partially_filled", "partial"} or str(filled) not in {"", "0", "0.0"}:
            fills += 1
    print(f"tagged fills this run: {fills}/{len(chosen)}")
    return 0 if fills >= min(10, len(chosen)) else 1


def main() -> int:
    args = sys.argv[1:]
    if not args:
        return sandbox_copy()
    key = os.environ.get("CT_API_KEY", "")
    if not key:
        print("CT_API_KEY is required for --bind/--live", file=sys.stderr)
        return 1
    if args == ["--bind"]:
        return bind(key)
    if args == ["--live"]:
        return live(key)
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
