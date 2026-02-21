import json
import requests
import config
import warnings
import os 
from db.connection import get_mongo_db, get_mongo_client

warnings.filterwarnings("ignore")


alpha_api = os.getenv("ALPHAVANTAGE_API_KEY")

async def fetch_earnings(ticker: str) -> dict:
    """Fetch earnings data from Alpha Vantage API."""
    url = f"https://www.alphavantage.co/query?function=EARNINGS&symbol={ticker}&apikey={alpha_api}"
    response = requests.get(url)
    if response.status_code != 200:
        raise Exception(f"HTTP Error fetching earnings for {ticker}: {response.status_code}")
    
    data = response.json()
    
    # Check for rate limit responses
    if "Note" in data:
        raise Exception(f"Rate Limit Hit for {ticker}: {data['Note']}")
    if "Information" in data:
        raise Exception(f"Rate Limit Hit for {ticker}: {data['Information']}")
    if "Error Message" in data:
        raise Exception(f"API Error for {ticker}: {data['Error Message']}")
    
    return data

async def fetch_income_statement(ticker: str) -> dict:
    """Fetch income statement data from Alpha Vantage API."""
    url = f"https://www.alphavantage.co/query?function=INCOME_STATEMENT&symbol={ticker}&apikey={alpha_api}"
    response = requests.get(url)
    if response.status_code != 200:
        raise Exception(f"HTTP Error fetching income statement for {ticker}: {response.status_code}")
    
    data = response.json()
    
    # Check for rate limit responses
    if "Note" in data:
        raise Exception(f"Rate Limit Hit for {ticker}: {data['Note']}")
    if "Information" in data:
        raise Exception(f"Rate Limit Hit for {ticker}: {data['Information']}")
    if "Error Message" in data:
        raise Exception(f"API Error for {ticker}: {data['Error Message']}")
    
    return data

async def fetch_earnings_call(ticker: str, quarter: str) -> dict:
    """Fetch earnings call transcript data from Alpha Vantage API."""
    url = f"https://www.alphavantage.co/query?function=EARNINGS_CALL_TRANSCRIPT&symbol={ticker}&quarter={quarter}&apikey={alpha_api}"
    response = requests.get(url)
    if response.status_code != 200:
        raise Exception(f"HTTP Error fetching earnings call for {ticker}: {response.status_code}")
    
    data = response.json()
    
    # Check for rate limit responses
    if "Note" in data:
        raise Exception(f"Rate Limit Hit for {ticker}: {data['Note']}")
    if "Information" in data:
        raise Exception(f"Rate Limit Hit for {ticker}: {data['Information']}")
    if "Error Message" in data:
        raise Exception(f"API Error for {ticker}: {data['Error Message']}")
    
    return data

async def insert_earnings(data: dict):
    db = get_mongo_db()
    """Insert earnings data into MongoDB."""
    if db is None:
        raise Exception("MongoDB not connected")
    collection = db.earnings

    # Use symbol as the unique identifier for upsert
    filter_query = {"symbol": data.get("symbol")}
    update_operation = {"$set": data}
    
    await collection.update_one(
        filter_query,
        update_operation,
        upsert=True
    )

async def insert_income_statement(data: dict):
    """Insert income statement data into MongoDB."""
    db = get_mongo_db()
    if db is None:
        raise Exception("MongoDB not connected")
    collection = db.income_stmt
    
    # Use symbol as the unique identifier for upsert
    filter_query = {"symbol": data.get("symbol")}
    update_operation = {"$set": data}
    
    await collection.update_one(
        filter_query,
        update_operation,
        upsert=True
    )

# async def insert_earnings_call(data: dict):
#     """Insert earnings call transcript data into MongoDB."""
#     if db is None:
#         raise Exception("MongoDB not connected")
#     collection = db.earnings_call
    
#     # Use symbol and quarter as unique identifiers for upsert
#     filter_query = {
#         "symbol": data.get("symbol"),
#         "quarter": data.get("quarter")
#     }
#     update_operation = {"$set": data}
    
#     await collection.update_one(
#         filter_query,
#         update_operation,
#         upsert=True
#     )