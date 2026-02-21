"""
Daily Data Collection Script

Runs scheduled data collection tasks by calling backend APIs:
- OHLCV data (daily interval)
- FRED economic data (daily category)
- News data (Polygon for all tickers)
- Twitter/Tweet data (for all stocks)
- Reddit data (for all stocks)

Schedule: Continuous loop, runs daily at 8:00 AM UTC
"""

import requests
import os
import sys
import time
from datetime import datetime, timedelta, timezone
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('/var/log/collector.log')
    ]
)
logger = logging.getLogger(__name__)

# Backend API base URL (from environment or default to docker service name)
BACKEND_URL = os.getenv("BACKEND_URL", "http://backend:8000")
API_TIMEOUT = 600  # 10 minutes timeout for long-running operations

def call_api(method: str, endpoint: str, **kwargs):
    """
    Helper function to call backend API with error handling
    
    Args:
        method: HTTP method ('GET' or 'POST')
        endpoint: API endpoint path
        **kwargs: Additional parameters (params, json, etc.)
    """
    url = f"{BACKEND_URL}{endpoint}"
    try:
        logger.info(f"Calling {method} {url}")
        if method.upper() == "GET":
            response = requests.get(url, timeout=API_TIMEOUT, **kwargs)
        else:
            response = requests.post(url, timeout=API_TIMEOUT, **kwargs)
        
        response.raise_for_status()
        result = response.json()
        logger.info(f"✅ Success: {endpoint}")
        return result
    except requests.exceptions.Timeout:
        logger.error(f"❌ Timeout: {endpoint} (exceeded {API_TIMEOUT}s)")
        return {"status": "error", "message": "Request timeout"}
    except requests.exceptions.RequestException as e:
        logger.error(f"❌ Error: {endpoint} - {str(e)}")
        return {"status": "error", "message": str(e)}
    except Exception as e:
        logger.error(f"❌ Unexpected error: {endpoint} - {str(e)}")
        return {"status": "error", "message": str(e)}


def collect_ohlcv():
    """Collect OHLCV data with 1-day interval (daily data)"""
    logger.info("=" * 60)
    logger.info("COLLECTING OHLCV DATA")
    logger.info("=" * 60)
    
    # Use 1d period for daily updates (last day of data)
    result = call_api("POST", "/data/collect/ohlcv", params={"period": "10y", "interval": "1d"})
    
    if result.get("status") == "ok":
        logger.info(f"OHLCV collection completed")
    else:
        logger.warning(f"OHLCV collection had issues: {result}")
    
    return result


def upload_ml_features():
    """Upload engineered features to Azure Blob Storage"""
    logger.info("=" * 60)
    logger.info("UPLOADING ML FEATURES TO AZURE")
    logger.info("=" * 60)
    
    result = call_api("POST", "/data/ml/feature-upload")
    
    if result.get("status") == "ok":
        logger.info(f"ML feature upload completed")
    else:
        logger.warning(f"ML feature upload had issues: {result}")
    
    return result


def collect_fred_daily():
    """Collect FRED economic data (daily category)"""
    logger.info("=" * 60)
    logger.info("COLLECTING FRED DAILY DATA")
    logger.info("=" * 60)
    
    result = call_api("POST", "/data/collect/fred/daily")
    
    if result.get("status") == "ok":
        logger.info(f"FRED daily data: {result.get('rows_inserted', 0)} rows inserted")
    else:
        logger.warning(f"FRED collection had issues: {result}")
    
    return result


def collect_news_data():
    """Collect news data from Polygon for all tickers (yesterday's news)"""
    logger.info("=" * 60)
    logger.info("COLLECTING NEWS DATA (POLYGON)")
    logger.info("=" * 60)
    
    # Get yesterday's date (news is typically available next day)
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    today = datetime.now().strftime("%Y-%m-%d")
    
    # Collect for MAG7 (high-priority stocks)
    logger.info(f"Collecting news for MAG7 ({yesterday} to {today})")
    mag7_result = call_api(
        "POST",
        "/data/collect/news/polygon_range_all",
        params={
            "category": "mag7",
            "start_date": yesterday,
            "end_date": today,
            "limit": 20
        }
    )
    
    # Collect for SPEC
    logger.info(f"Collecting news for SPEC ({yesterday} to {today})")
    spec_result = call_api(
        "POST",
        "/data/collect/news/polygon_range_all",
        params={
            "category": "spec",
            "start_date": yesterday,
            "end_date": today,
            "limit": 10
        }
    )
    
    return {
        "mag7": mag7_result,
        "spec": spec_result
    }


def collect_twitter_data():
    """Collect Twitter/Tweet data for all stocks (yesterday's tweets)"""
    logger.info("=" * 60)
    logger.info("COLLECTING TWITTER DATA")
    logger.info("=" * 60)
    
    # Get yesterday's date range
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    today = datetime.now().strftime("%Y-%m-%d")
    
    logger.info(f"Collecting tweets from {yesterday} to {today}")
    result = call_api(
        "POST",
        "/sentiment/twt-fetch-all-stocks",
        params={
            "start_date": yesterday,
            "end_date": today
        }
    )
    
    if result.get("status") == "ok":
        summary = result.get("summary", {})
        logger.info(f"Twitter collection: {summary.get('total_inserted', 0)} tweets inserted")
    else:
        logger.warning(f"Twitter collection had issues: {result}")
    
    return result


def collect_reddit_data():
    """Collect Reddit data for all stocks"""
    logger.info("=" * 60)
    logger.info("COLLECTING REDDIT DATA")
    logger.info("=" * 60)
    
    result = call_api("POST", "/sentiment/reddit-fetch-all-stocks")
    
    if result.get("status") == "ok":
        summary = result.get("summary", {})
        logger.info(f"Reddit collection: {summary.get('total_posts', 0)} posts collected")
    else:
        logger.warning(f"Reddit collection had issues: {result}")
    
    return result


def run_collection():
    """Run a single data collection cycle"""
    logger.info("\n" + "=" * 60)
    logger.info("DAILY DATA COLLECTION STARTED")
    logger.info(f"Timestamp: {datetime.now().isoformat()}")
    logger.info("=" * 60 + "\n")
    
    start_time = datetime.now()
    results = {}
    
    # Run all collection tasks
    try:
        # 1. OHLCV data (most important - run first)
        results['ohlcv'] = collect_ohlcv()
        
        # 2. ML Feature Upload (right after OHLCV)
        results['ml_features'] = upload_ml_features()
        
        # 3. FRED economic data
        results['fred'] = collect_fred_daily()
        
        # 4. News data
        # results['news'] = collect_news_data()
        
        # 5. Twitter data
        # results['twitter'] = collect_twitter_data()
        
        # 6. Reddit data
        results['reddit'] = collect_reddit_data()
        
    except Exception as e:
        logger.error(f"Critical error during collection: {str(e)}")
        results['critical_error'] = str(e)
    
    # Summary
    end_time = datetime.now()
    duration = (end_time - start_time).total_seconds()
    
    logger.info("\n" + "=" * 60)
    logger.info("DAILY DATA COLLECTION COMPLETED")
    logger.info(f"Duration: {duration:.2f} seconds ({duration/60:.2f} minutes)")
    logger.info("=" * 60)
    
    # Log summary of each task
    for task, result in results.items():
        status = result.get('status', 'unknown') if isinstance(result, dict) else 'unknown'
        logger.info(f"  {task}: {status}")
    
    logger.info("=" * 60 + "\n")
    
    return results


def main():
    """Main loop - runs continuously and executes collection at scheduled time"""
    logger.info("\n" + "=" * 80)
    logger.info("DATA COLLECTOR SERVICE STARTED")
    logger.info(f"Container started at: {datetime.now(timezone.utc).isoformat()} UTC")
    logger.info("Schedule: Daily at 19:00 PM UTC")
    logger.info("=" * 80 + "\n")
    
    # Wait for backend to be ready
    logger.info("Waiting for backend to be ready...")
    max_retries = 30
    for i in range(max_retries):
        try:
            response = requests.get(f"{BACKEND_URL}/docs", timeout=5)
            if response.status_code == 200:
                logger.info("✅ Backend is ready!")
                break
        except Exception as e:
            if i < max_retries - 1:
                logger.info(f"Backend not ready yet, retrying... ({i+1}/{max_retries})")
                time.sleep(10)
            else:
                logger.warning(f"Backend may not be ready, but continuing anyway...")
    
    # Track last run time
    last_run_time = None
    
    # Main loop
    while True:
        try:
            now = datetime.now(timezone.utc)
            current_hour = now.hour
            current_minute = now.minute
            # Check if it's 19:00 and we haven't run in the last hour
            if current_hour == 19 and current_minute == 0:
                if last_run_time is None or (now - last_run_time).total_seconds() > 3600:
                    logger.info(f"Triggering collection at {now.isoformat()} UTC")
                    run_collection()
                    last_run_time = now
                else:
                    logger.debug(f"Already ran within the last hour, skipping...")
            
            # Sleep for 60 seconds before checking again
            time.sleep(60)
            
        except KeyboardInterrupt:
            logger.info("\n" + "=" * 80)
            logger.info("COLLECTOR SERVICE STOPPED (KeyboardInterrupt)")
            logger.info("=" * 80)
            break
        except Exception as e:
            logger.error(f"Unexpected error in main loop: {str(e)}")
            logger.info("Waiting 5 minutes before retrying...")
            time.sleep(300)  # Wait 5 minutes before retrying


if __name__ == "__main__":
    main()
