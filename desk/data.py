"""Market data helpers. Bars are 1-minute, regular session, DatetimeIndex (US/Eastern, tz-naive),
columns: open, high, low, close, volume.

Sources:
- CSV files you saved (data/private/bars/SYMBOL.csv with a 'timestamp' column)
- yfinance (optional, unofficial, 1-minute bars only for recent days): pip install -e ".[data]"
- Robinhood Trading MCP get_equity_historicals, saved to CSV by your MCP client
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def load_bars_csv(path) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["timestamp"]).set_index("timestamp").sort_index()
    df.columns = [c.lower() for c in df.columns]
    return df[["open", "high", "low", "close", "volume"]]


def load_bars_dir(directory) -> dict[str, pd.DataFrame]:
    return {p.stem.upper(): load_bars_csv(p) for p in sorted(Path(directory).glob("*.csv"))}


def save_bars_dir(bars: dict[str, pd.DataFrame], directory) -> None:
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    for sym, df in bars.items():
        df.rename_axis("timestamp").to_csv(d / f"{sym}.csv")


def fetch_yfinance(symbols: list[str], period: str = "7d", interval: str = "1m") -> dict[str, pd.DataFrame]:
    """Recent intraday bars from Yahoo via yfinance. Unofficial; fine for research, not for execution."""
    import yfinance as yf  # optional dependency

    out = {}
    for sym in symbols:
        df = yf.download(sym, period=period, interval=interval, prepost=False, progress=False, auto_adjust=False)
        if df.empty:
            continue
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df.columns = [c.lower() for c in df.columns]
        if df.index.tz is not None:
            df.index = df.index.tz_convert("America/New_York").tz_localize(None)
        out[sym] = df[["open", "high", "low", "close", "volume"]]
    return out


def sessions(df: pd.DataFrame) -> list:
    return sorted(set(df.index.date))


def session(df: pd.DataFrame, day) -> pd.DataFrame:
    return df[df.index.date == day]


def daily_bars(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(df.index.date)
    return pd.DataFrame({
        "open": g["open"].first(),
        "high": g["high"].max(),
        "low": g["low"].min(),
        "close": g["close"].last(),
        "volume": g["volume"].sum(),
    })


def atr(daily: pd.DataFrame, n: int = 14) -> float:
    """Average true range over the last n sessions of a daily frame."""
    prev_close = daily["close"].shift(1)
    tr = pd.concat([
        daily["high"] - daily["low"],
        (daily["high"] - prev_close).abs(),
        (daily["low"] - prev_close).abs(),
    ], axis=1).max(axis=1)
    return float(tr.tail(n).mean())


def fetch_option_chain_yf(symbol: str, now=None, max_dte: int = 10) -> pd.DataFrame:
    """Listed option chain from Yahoo via yfinance (delayed; fine for paper, not for live pricing).
    Columns: expiry, strike, kind, bid, ask, volume, open_interest, vendor_iv."""
    import yfinance as yf  # optional dependency

    now = pd.Timestamp(now or pd.Timestamp.now())
    tk = yf.Ticker(symbol)
    frames = []
    for exp in tk.options:
        dte = (pd.Timestamp(exp) - now.normalize()).days
        if dte < 0 or dte > max_dte:
            continue
        ch = tk.option_chain(exp)
        for kind, df in (("call", ch.calls), ("put", ch.puts)):
            frames.append(pd.DataFrame({
                "expiry": pd.Timestamp(exp).date(), "strike": df["strike"], "kind": kind,
                "bid": df["bid"].fillna(0.0), "ask": df["ask"].fillna(0.0),
                "volume": df["volume"].fillna(0).astype(int), "open_interest": df["openInterest"].fillna(0).astype(int),
                "vendor_iv": df["impliedVolatility"],
            }))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(
        columns=["expiry", "strike", "kind", "bid", "ask", "volume", "open_interest", "vendor_iv"])
