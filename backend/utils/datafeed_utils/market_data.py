# import asyncio
# import asyncpg
import yfinance as yf
import pandas as pd
import os
from datetime import timezone
import pytz
import numpy as np
from db.connection import get_pg_pool
import warnings

warnings.filterwarnings("ignore")

# New York timezone for US stock market data
NY_TZ = pytz.timezone('America/New_York')

async def fetch_ohlcv_with_actions(ticker: str, period="10y", interval="1d"):
    """Fetch OHLCV plus dividends and stock splits."""
    tk = yf.Ticker(ticker)
    df = tk.history(period=period, interval=interval, actions=True)
    df.reset_index(inplace=True)
    # Ensure columns exist
    if "Dividends" not in df.columns:
        df["Dividends"] = 0
    if "Stock Splits" not in df.columns:
        df["Stock Splits"] = 0
    return df

async def insert_ohlcv(df: pd.DataFrame, ticker: str):
    """Insert OHLCV + dividends + splits into Postgres."""
    pool = get_pg_pool()
    async with pool.acquire() as conn:
        # Create table if not exists
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS ohlcv (
                id SERIAL PRIMARY KEY,
                ticker TEXT NOT NULL,
                ts TIMESTAMPTZ NOT NULL,
                open NUMERIC,
                high NUMERIC,
                low NUMERIC,
                close NUMERIC,
                volume BIGINT,
                dividends NUMERIC DEFAULT 0,
                stock_splits NUMERIC DEFAULT 0,
                UNIQUE(ticker, ts)
            )
        """)

        # Vectorized timezone conversion
        dates = pd.to_datetime(df['Date'])
        
        # Convert to New York timezone using vectorized operations
        if dates.dt.tz is None:
            # If naive, localize to NY timezone
            dates = dates.dt.tz_localize(NY_TZ)
        else:
            # Convert to NY timezone
            dates = dates.dt.tz_convert(NY_TZ)
        
        # Prepare batch data using vectorized operations

        batch_data = list(zip(
            [ticker] * len(df),  # ticker column
            np.array(dates.dt.to_pydatetime()),  # timestamp column (wrap in np.array to avoid deprecation warning)
            df['Open'].astype(float),
            df['High'].astype(float), 
            df['Low'].astype(float),
            df['Close'].astype(float),
            df['Volume'].astype(int),
            df['Dividends'].fillna(0).astype(float) if 'Dividends' in df.columns else [0.0] * len(df),
            df['Stock Splits'].fillna(0).astype(float) if 'Stock Splits' in df.columns else [0.0] * len(df)
        ))
        
        # Batch insert all rows at once
        if batch_data:
            await conn.executemany("""
                INSERT INTO ohlcv
                (ticker, ts, open, high, low, close, volume, dividends, stock_splits)
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
                ON CONFLICT (ticker, ts) DO NOTHING 
            """, batch_data)


async def process_ticker(ticker: str, universe_name: str, period: str, interval: str):
    try:
        df = await fetch_ohlcv_with_actions(ticker, period=period, interval=interval)
        await insert_ohlcv(df, ticker)
        msg = f"Inserted {len(df)} rows for {ticker} in universe {universe_name}"
        print(msg)
        return {"ticker": ticker, "rows": len(df), "universe": universe_name}
    except Exception as e:
        return {"ticker": ticker, "error": str(e)}