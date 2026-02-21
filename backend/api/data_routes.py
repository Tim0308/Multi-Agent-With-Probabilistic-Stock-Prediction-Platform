from fastapi import APIRouter
from utils.datafeed_utils import market_data, earnings_data, news_data, macro_data, feature_engineering
from db.connection import get_pg_pool
import config
import asyncio
from typing import List, Dict, Any 
import time
router = APIRouter(
    prefix="/data",
    tags=["data-collection"]
)

### FOR OHLCV DATA ###
@router.post("/collect/ohlcv")
async def collect_ohlcv_data(period: str = "10y", interval: str = "1d"):
  
    tasks = []
    for universe_name, tickers in config.universe.items():
        for ticker in tickers:
            tasks.append(market_data.process_ticker(ticker, universe_name, period, interval))

    # Run all ticker fetch/insert operations concurrently
    results = await asyncio.gather(*tasks, return_exceptions=True)

    return {"status": "ok", "results": results}

### FOR EARNINGS DATA ###
@router.post("/collect/earnings")
async def collect_earnings_data():
    """Collect earnings data for all tickers (excluding indices)"""
    results = []
    
    for universe_name in config.universe.keys():
        if universe_name in ("indices", "mag7", "spec"):
            continue  # Skip indices universe
        
        # Fetch earnings data for all tickers in this universe
        fetch_tasks = []
        tickers = config.universe[universe_name]
        
        for ticker in tickers:
            fetch_tasks.append(earnings_data.fetch_earnings(ticker))
        
        # Execute all fetch operations in parallel
        earnings_results = await asyncio.gather(*fetch_tasks, return_exceptions=True)
        
        # Process results and create insert tasks for successful fetches
        insert_tasks = []
        successful_data = []
        
        for i, result in enumerate(earnings_results):
            ticker = tickers[i]
            if isinstance(result, Exception):
                print(f"Error fetching earnings for {ticker}: {result}")
                results.append({"ticker": ticker, "status": "fetch_error", "error": str(result)})
            else:
                # result is a dict here (JSON from API response)
                if isinstance(result, dict):
                    successful_data.append({"symbol": ticker, "data": result})
                    insert_tasks.append(earnings_data.insert_earnings(result))
        
        # Execute all insert operations in parallel
        if insert_tasks:
            insert_results = await asyncio.gather(*insert_tasks, return_exceptions=True)
            
            # Process insert results
            for i, insert_result in enumerate(insert_results):
                data_info = successful_data[i]
                ticker = data_info["symbol"]
                if isinstance(insert_result, Exception):
                    print(f"Error inserting earnings for {ticker}: {insert_result}")
                    results.append({"symbol": ticker, "status": "insert_error", "error": str(insert_result)})
                else:
                    results.append({"symbol": ticker, "status": "success"})

    return {"status": "completed", "results": results}


@router.post("/collect/income_stmt")
async def collect_income_stmt_data():
    """Collect income statement data for all tickers (excluding indices)"""
    results = []
    
    for universe_name in config.universe.keys():
        if universe_name in ("indices", "mag7", "spec"):
            continue  # Skip indices universe
        
        fetch_tasks = []
        tickers = config.universe[universe_name]
        
        for ticker in tickers:
            fetch_tasks.append(earnings_data.fetch_income_statement(ticker))
        
        income_results = await asyncio.gather(*fetch_tasks, return_exceptions=True)
        
        insert_tasks = []
        successful_data = []
        
        for i, result in enumerate(income_results):
            ticker = tickers[i]
            if isinstance(result, Exception):
                print(f"Error fetching income statement for {ticker}: {result}")
                results.append({"ticker": ticker, "status": "fetch_error", "error": str(result)})
            else:
                # result is a dict here (JSON from API response)
                if isinstance(result, dict):
                    result["symbol"] = ticker
                    successful_data.append({"symbol": ticker, "data": result})
                    insert_tasks.append(earnings_data.insert_income_statement(result))
        
        if insert_tasks:
            insert_results = await asyncio.gather(*insert_tasks, return_exceptions=True)
            
            for i, insert_result in enumerate(insert_results):
                data_info = successful_data[i]
                symbol = data_info["symbol"]
                if isinstance(insert_result, Exception):
                    print(f"Error inserting income statement for {symbol}: {insert_result}")
                    results.append({"symbol": symbol, "status": "insert_error", "error": str(insert_result)})
                else:
                    results.append({"symbol": symbol, "status": "success"})
    
    return {"status": "completed", "results": results}



"""
for earnings call transcripts, can try 
- agent will try to find transcript from mongoDB first (should only try to look for it if the dates in user query is close to earnings date)
- if not found, make a request through MCP server, then store the results in mongoDB for future use
"""
# @router.post("/collect/earnings_call/{quarter}")
# async def collect_earnings_call_data():
#     """Collect earnings call data for all tickers (excluding indices)"""
#     # Note: This endpoint requires a quarter parameter, so it's more complex
#     return {"status": "not_implemented", "message": "Earnings call collection requires quarter specification"}
    
### FOR NEWS DATA ###
@router.get("/test/polygon")
async def test_polygon_connection():
    """Test Polygon API connection"""
    try:
        result = await news_data.test_polygon_direct()
        return result
    except Exception as e:
        return {"error": str(e)}

@router.post("/collect/news/finnhub/{ticker}")
async def collect_finnhub_news(ticker: str, from_date: str, to_date: str):
    """
    Collect news data from Finnhub for a specific ticker
    
    Args:
        ticker: Stock ticker symbol (e.g., 'AAPL')
        from_date: Start date in YYYY-MM-DD format
        to_date: End date in YYYY-MM-DD format
    """
    try:
        news_result = await news_data.get_finnhub_news_for_ticker(ticker, from_date, to_date)
        return {
            "status": "ok",
            "ticker": ticker,
            "platform": "finnhub",
            "articles_count": news_result.get('count', 0),
            "from_date": from_date,
            "to_date": to_date,
            "data": news_result
        }
    except Exception as e:
        return {"status": "error", "ticker": ticker, "platform": "finnhub", "message": str(e)}

@router.post("/collect/news/polygon/{ticker}")
async def collect_polygon_news(ticker: str, published_date: str, limit: int = 10):
    """
    Collect news data from Polygon.io for a specific ticker and single date
    
    Args:
        ticker: Stock ticker symbol (e.g., 'AAPL')
        published_date: Date in YYYY-MM-DD format
        limit: Maximum number of articles to fetch
    """
    try:
        news_result = await news_data.get_polygon_news_for_ticker(ticker, published_date, limit)
        return {
            "status": "ok",
            "ticker": ticker,
            "platform": "polygon",
            "articles_count": news_result.get('count', 0),
            "published_date": published_date,
            "limit": limit,
            "data": news_result
        }
    except Exception as e:
        return {"status": "error", "ticker": ticker, "platform": "polygon", "message": str(e)}

@router.post("/collect/news/polygon_range/{ticker}")
async def collect_polygon_news_range(ticker: str, start_date: str, end_date: str, limit: int = 10):
    """
    Collect news data from Polygon.io for a date range.
    Since Polygon API only supports single-day queries, this endpoint
    will fetch news for each day in the range and aggregate the results.
    
    Args:
        ticker: Stock ticker symbol (e.g., 'AAPL')
        start_date: Start date in YYYY-MM-DD format
        end_date: End date in YYYY-MM-DD format
        limit: Maximum number of articles to fetch per day (default: 10)
    
    Example:
        POST /data/collect/news/polygon_range/AAPL?start_date=2025-09-01&end_date=2025-09-07&limit=10
    """
    try:
        news_result = await news_data.get_polygon_news_date_range(ticker, start_date, end_date, limit)
        return {
            "status": "ok",
            "ticker": ticker,
            "platform": "polygon_range",
            "articles_count": news_result.get('count', 0),
            "days_processed": news_result.get('days_count', 0),
            "start_date": start_date,
            "end_date": end_date,
            "limit_per_day": limit,
            "data": news_result
        }
    except Exception as e:
        return {"status": "error", "ticker": ticker, "platform": "polygon_range", "message": str(e)}


@router.post("/collect/news/polygon_range_all")
async def collect_polygon_news_range_all(category: str, start_date: str, end_date: str, limit: int = 10):
    """
    Collect news data from Polygon.io for multiple tickers in a date range.
    Processes tickers sequentially to avoid rate limiting.
    
    Args:
        category: Universe category from config (e.g., 'mag7', 'sp500', 'nasdaq100')
        start_date: Start date in YYYY-MM-DD format
        end_date: End date in YYYY-MM-DD format
        limit: Maximum number of articles to fetch per day per ticker (default: 10)
    
    Example:
        POST /data/collect/news/polygon_range_all?category=mag7&start_date=2025-09-01&end_date=2025-09-07&limit=10
    
    Returns:
        Dictionary with status and results for each ticker
    """
    
    
    try:
        # Get tickers from config
        tickers = config.universe.get(category, [])
        if not tickers:
            return {
                "status": "error",
                "platform": "polygon_range_all",
                "message": f"Invalid category '{category}' or no tickers found"
            }
        
        # Process tickers sequentially to avoid rate limiting
        processed_results = []
        success_count = 0
        error_count = 0
        total_articles = 0
        
        for idx, ticker in enumerate(tickers):
            try:
                print(f"Processing ticker {idx+1}/{len(tickers)}: {ticker}")
                result = await news_data.get_polygon_news_date_range(ticker, start_date, end_date, limit)
                
                success_count += 1
                article_count = result.get('count', 0)
                total_articles += article_count
                processed_results.append({
                    "ticker": ticker,
                    "status": "success",
                    "articles_count": article_count,
                    "days_processed": result.get('days_count', 0),
                    "data": result
                })
                
                # Add delay between tickers (blocking sleep to enforce rate limit)
                if idx < len(tickers) - 1:
                    time.sleep(1.0)  # 1 second delay between tickers
                    
            except Exception as e:
                error_count += 1
                error_msg = str(e)
                print(f"Error processing ticker {ticker}: {error_msg}")
                processed_results.append({
                    "ticker": ticker,
                    "status": "error",
                    "error": error_msg
                })
                
                # Wait longer after errors
                if idx < len(tickers) - 1:
                    if '429' in error_msg:
                        time.sleep(30)  # Wait 30s after rate limit
                    else:
                        time.sleep(2)  # Wait 2s after other errors
        
        return {
            "status": "completed",
            "platform": "polygon_range_all",
            "summary": {
                "category": category,
                "total_tickers": len(tickers),
                "success_count": success_count,
                "error_count": error_count,
                "total_articles": total_articles,
                "start_date": start_date,
                "end_date": end_date,
                "limit_per_day": limit
            },
            "results": processed_results
        }
    except Exception as e:
        return {
            "status": "error",
            "platform": "polygon_range_all",
            "message": str(e)
        }


@router.post("/collect/fred/{category}")
async def collect_fred_data(category: str):
    """
    Collect FRED economic data for a specified category (monthly, quarterly, daily)
    
    Args:
        category: One of 'monthly', 'quarterly', 'daily'
    """
    if category not in ("monthly", "quarterly", "daily"):
        return {"status": "error", "message": "Invalid category. Choose from 'monthly', 'quarterly', or 'daily'."}
    
    try:
        df = await macro_data.fetch_fred_data_category(category)
        await macro_data.insert_fred_data(df, category)
        return {"status": "ok", "category": category, "rows_inserted": len(df)}
    except Exception as e:
        return {"status": "error", "category": category, "message": str(e)}


@router.post("/ml/feature-upload")
async def ml_feature_upload():
    """
    Engineer features from OHLCV data and upload to Azure Blob Storage.
    
    This endpoint:
    1. Loads raw OHLCV data from PostgreSQL
    2. Runs feature engineering pipeline (technical indicators, market features)
    3. Uploads processed data and config to Azure Blob Storage
    
    Returns:
        dict: Status and summary of processed data
    """
    try:
        # Call async feature_upload directly
        await feature_engineering.feature_upload()
        
        return {
            "status": "ok",
            "message": "Feature engineering completed and uploaded to Azure"
        }
    except Exception as e:
        return {
            "status": "error",
            "message": str(e)
        }





