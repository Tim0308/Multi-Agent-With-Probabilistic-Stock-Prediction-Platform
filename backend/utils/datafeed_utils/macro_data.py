import json
import requests
import config
import warnings
import os
import pandas as pd
import numpy as np
import asyncio

from db.connection import get_pg_pool
from fredapi import Fred

warnings.filterwarnings("ignore")

fred_api_key = os.getenv("FRED_API_KEY")
fred = Fred(api_key=fred_api_key)

async def fetch_fred_data(series_id: str, observation_start: str = "2015-01-01"):
    """Fetch economic data from FRED API."""
    try:
        data = fred.get_series(series_id, observation_start=observation_start)
        df = pd.DataFrame(data, columns=[series_id]).reset_index().rename(columns={"index": "date"})
        return df
    except Exception as e:
        raise Exception(f"Error fetching FRED data for {series_id}: {str(e)}")

async def fetch_fred_data_category(category: str):
    """Fetch economic data from FRED API based on category."""
    if category == "monthly":
        series_dict = config.monthly_fred
    elif category == "quarterly":
        series_dict = config.quarterly_fred
    elif category == "daily":
        series_dict = config.daily_fred
    else:
        raise ValueError("Invalid category. Choose from 'monthly', 'quarterly', or 'daily'.")

    # Create tasks for all series fetches to run in parallel
    tasks = []
    for series_id in series_dict.keys():
        tasks.append(fetch_fred_data(series_id))
    
    # Wait for all fetch operations to complete
    all_data = await asyncio.gather(*tasks)
    
    # Merge all DataFrames - outer join on date
    if not all_data:
        raise Exception("No data retrieved from FRED API")
    
    combined_df = all_data[0]
    for df in all_data[1:]:
        combined_df = pd.merge(combined_df, df, on="date", how="outer")
    
    # Melt to long format
    combined_df = combined_df.melt(id_vars=['date'], var_name='series_id', value_name='value')
    return combined_df

async def insert_fred_data(df: pd.DataFrame, category: str):
    """Insert FRED data into PostgreSQL."""
    pool = get_pg_pool()
    if pool is None:
        raise Exception("PostgreSQL pool not initialized")
    
    async with pool.acquire() as conn:
        # Create table if not exists (should match schema)
        await conn.execute(f"""
            CREATE TABLE IF NOT EXISTS fred_{category} (
                id SERIAL PRIMARY KEY,
                series_id TEXT NOT NULL,
                date DATE NOT NULL,
                value NUMERIC,
                UNIQUE(series_id, date)
            )
        """)

        # Convert numpy.datetime64 to Python date objects
        # Only keep year, month, day (no time component)
        df_copy = df.copy()
        df_copy['date'] = pd.to_datetime(df_copy['date']).dt.date
        
        # Insert data with converted dates
        records = df_copy.to_records(index=False)
        values = [(record.date, record.series_id, float(record.value)) 
                 for record in records]
        
        await conn.executemany(f"""
            INSERT INTO fred_{category} (date, series_id, value)
            VALUES ($1, $2, $3)
            ON CONFLICT (series_id, date) DO UPDATE SET value = EXCLUDED.value
        """, values)
    


