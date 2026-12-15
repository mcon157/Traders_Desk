"""Crypto market data (public endpoints, no API key) and the venue fee model.

Data
- Coinbase Exchange public candles: up to 300 bars per request, newest first,
  rows [time, low, high, open, close, volume].
- Kraken public OHLC: rows [time, open, high, low, close, vwap, volume, count].
Bars are stored per symbol in data/private/crypto/<SYMBOL>.csv in UTC, tz-naive.

Fees
At a $500 account size every venue sits in its lowest-volume tier. Round-trip cost, not the
signal, decides whether short-horizon crypto trading can work; see docs/research/05.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

UA = {"User-Agent": "traders-desk/0.2 (+https://github.com/mcon157/Traders_Desk)"}


def _get_json(url: str, timeout: float = 15.0):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def parse_coinbase_candles(rows) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    df = pd.DataFrame(rows, columns=["time", "low", "high", "open", "close", "volume"])
    df["timestamp"] = pd.to_datetime(df["time"], unit="s")
    return df.set_index("timestamp").sort_index()[["open", "high", "low", "close", "volume"]].astype(float)


def parse_kraken_ohlc(payload: dict) -> pd.DataFrame:
    if payload.get("error"):
        raise RuntimeError(f"kraken error: {payload['error']}")
    key = next(k for k in payload["result"] if k != "last")
    df = pd.DataFrame(payload["result"][key], columns=["time", "open", "high", "low", "close", "vwap", "volume", "count"])
    df["timestamp"] = pd.to_datetime(df["time"].astype(int), unit="s")
    return df.set_index("timestamp").sort_index()[["open", "high", "low", "close", "volume"]].astype(float)


def fetch_coinbase(product: str, start: datetime, end: datetime, granularity: int = 60) -> pd.DataFrame:
    """1-minute (granularity=60) candles between start and end (UTC), paging 300 bars at a time."""
    frames, step = [], timedelta(seconds=granularity * 300)
    cur = start
    while cur < end:
        nxt = min(cur + step, end)
        q = urllib.parse.urlencode({"granularity": granularity, "start": cur.isoformat(), "end": nxt.isoformat()})
        frames.append(parse_coinbase_candles(_get_json(f"https://api.exchange.coinbase.com/products/{product}/candles?{q}")))
        cur = nxt
        time.sleep(0.35)  # stay well under the public rate limit
    df = pd.concat(frames) if frames else parse_coinbase_candles([])
    return df[~df.index.duplicated(keep="last")].sort_index()


def fetch_kraken(pair: str, since: datetime | None = None, interval: int = 1) -> pd.DataFrame:
    q = {"pair": pair, "interval": interval}
    if since:
        q["since"] = int(since.replace(tzinfo=timezone.utc).timestamp())
    return parse_kraken_ohlc(_get_json(f"https://api.kraken.com/0/public/OHLC?{urllib.parse.urlencode(q)}"))


def update_store(symbol: str, store_dir, lookback_minutes: int = 600) -> pd.DataFrame:
    """Append the newest closed 1-minute candles for symbol to the local CSV store and return the full frame."""
    d = Path(store_dir)
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{symbol}.csv"
    old = pd.read_csv(path, parse_dates=["timestamp"]).set_index("timestamp") if path.exists() else None
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0, tzinfo=None)
    start = (old.index[-1] - timedelta(minutes=5)) if old is not None and len(old) else now - timedelta(minutes=lookback_minutes)
    new = fetch_coinbase(symbol, start, now)
    new = new[new.index < now]                       # drop the still-forming minute
    df = new if old is None else pd.concat([old, new])
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df.rename_axis("timestamp").to_csv(path)
    return df


def resample(bars: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """Aggregate 1-minute bars into closed N-minute bars (labels = bar start)."""
    if minutes == 1:
        return bars
    agg = bars.resample(f"{minutes}min", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()
    last_start = bars.index[-1].floor(f"{minutes}min")
    if bars.index[-1] < last_start + pd.Timedelta(minutes=minutes - 1):
        agg = agg[agg.index < last_start]               # the newest bucket is not complete yet
    return agg


def round_trip_cost(venue: dict, entry: str = "taker", exit_: str = "taker", slippage_bps: float = 0.0) -> float:
    """Fraction of notional paid to get in and out (fees both sides plus slippage both sides)."""
    return (venue[f"{entry}_bps"] + venue[f"{exit_}_bps"] + 2 * slippage_bps) / 1e4
