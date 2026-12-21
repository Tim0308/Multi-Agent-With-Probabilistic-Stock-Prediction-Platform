import asyncpg
import requests
import asyncpraw
import asyncio
import os
from fastapi import APIRouter, HTTPException
from datetime import datetime, timezone, timedelta
from config import universe, subreddits
from reddit_config import REDDIT_CONFIG, validate_reddit_config
from utils.datafeed_utils.sentiment_data import fetch_and_insert_tweets, fetch_and_insert_reddit_posts


router = APIRouter(prefix="/sentiment", tags=["sentiment"])

# Twitter API configuration for other functions still using direct API calls
API_URL = "https://api.twitterapi.io/twitter/tweet/advanced_search"
API_KEY = os.getenv("TWITTER_API_KEY")
TWITTER_DATE_FORMAT = "%a %b %d %H:%M:%S %z %Y"

def normalize_created_at(date_str):
    """Parse Twitter date string to datetime object"""
    if not date_str:
        return None
    try:
        dt = datetime.strptime(date_str, TWITTER_DATE_FORMAT)
        dt_utc = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt_utc
    except Exception as e:
        print(f"Failed to parse date '{date_str}': {e}")
        return None

@router.post("/twt-fetch-and-insert")
async def twt_fetch_and_insert(query: str, start_date: str, end_date: str, max_results: int = 50):
    """Fetch tweets for a single query and insert into PostgreSQL (with pagination support)"""
    return await fetch_and_insert_tweets(query, start_date, end_date, max_results, ticker=query[1:].upper())


# ============================================================================
# FETCH ALL STOCKS - Parallel tweet collection for all stocks
# ============================================================================

@router.post("/twt-fetch-all-stocks")
async def twt_fetch_all_stocks(start_date: str, end_date: str):
    """
    Fetch tweets for ALL stocks from 2023-01-01 to 2025-10-01
    Processes all stocks in parallel with date chunking for optimal performance
    """
    try:
        # Configuration
        START_DATE = start_date
        END_DATE = end_date
        CHUNK_DAYS = 1  # Process DAILY 
        MAX_CONCURRENT = 20  
        BATCH_SIZE = 100  
        
        # Get all stocks (exclude indices)
        all_stocks = []
        for group, tickers in universe.items():
            if group not in ("indices"):
                all_stocks.extend(tickers)
        
        # Generate date chunks
        chunks = []
        current = datetime.strptime(START_DATE, "%Y-%m-%d")
        end = datetime.strptime(END_DATE, "%Y-%m-%d")
        
        while current < end:
            # For Twitter API: "since" is inclusive, "until" is exclusive
            # So for 2025-01-01, we need since:2025-01-01 until:2025-01-02
            chunk_start = current
            chunk_end = current + timedelta(days=CHUNK_DAYS)  
            chunk_end = min(chunk_end, end)  
            
            chunks.append((
                chunk_start.strftime("%Y-%m-%d"),
                chunk_end.strftime("%Y-%m-%d")
            ))
            current = chunk_end  # Move to next chunk
        
        # Log initialization
        print(f"\n{'='*60}")
        print(f"STARTING PARALLEL TWEET COLLECTION")
        print(f"{'='*60}")
        print(f"Stocks: {len(all_stocks)} ({', '.join(all_stocks)})")
        print(f"Date range: {START_DATE} to {END_DATE}")
        print(f"Date chunks: {len(chunks)} ({CHUNK_DAYS}-day periods)")
        print(f"Total tasks: {len(all_stocks) * len(chunks)}")
        print(f"Max concurrent: {MAX_CONCURRENT}")
        print(f"{'='*60}\n")
        
        start_time = datetime.now()
        
        # Create semaphore for rate limiting
        semaphore = asyncio.Semaphore(MAX_CONCURRENT)
        
        # Only stop this import. Other requests may use a different configuration.
        shutdown = None

        async def fetch_chunk(stock: str, start: str, end: str):
            """Fetch tweets for one stock + date chunk with rate limiting"""
            nonlocal shutdown
            async with semaphore:
                if shutdown is not None:
                    return None
                try:
                    query = f"${stock}"
                    result = await fetch_and_insert_tweets(query, start, end, ticker=stock)
                    if result.get("code") == "service_discontinued":
                        shutdown = result
                    
                    # Log results
                    inserted = result.get("inserted", 0)
                    status = result.get("status")
                    
                    if status == "ok" and isinstance(inserted, int) and inserted > 0:
                        print(f"✅ {stock} [{start}]: {inserted} tweets")
                    elif status == "ok" and inserted == 0:
                        print(f"⚠️  {stock} [{start}]: 0 tweets found")
                    else:
                        msg = result.get("message", "Unknown error")
                        print(f"❌ {stock} [{start}]: {msg}")
                    
                    return {
                        "stock": stock,
                        "date_range": f"{start} to {end}",
                        "status": status,
                        "inserted": inserted,
                        "message": result.get("message", "")
                    }
                except Exception as e:
                    print(f"{stock} [{start}]: EXCEPTION - {str(e)}")
                    return {
                        "stock": stock,
                        "date_range": f"{start} to {end}",
                        "status": "error",
                        "inserted": 0,
                        "message": str(e)
                    }
        
        # Create coroutines only for the current batch so we can stop early.
        tasks = [
            (stock, start, end)
            for stock in all_stocks
            for start, end in chunks
        ]
        
        # Execute tasks in batches with progress tracking
        results = []
        for i in range(0, len(tasks), BATCH_SIZE):
            batch = tasks[i:i + BATCH_SIZE]
            batch_num = i // BATCH_SIZE + 1
            total_batches = (len(tasks) - 1) // BATCH_SIZE + 1
            
            print(f"\n🔄 Batch {batch_num}/{total_batches} ({len(batch)} tasks)...")
            
            batch_start = datetime.now()
            batch_results = await asyncio.gather(
                *(fetch_chunk(*args) for args in batch), return_exceptions=True
            )
            batch_results = [r for r in batch_results if r is not None]
            batch_duration = (datetime.now() - batch_start).total_seconds()
            
            results.extend(batch_results)
            if shutdown is not None:
                break
            
            # Batch statistics
            batch_success = sum(1 for r in batch_results if isinstance(r, dict) and r.get("status") == "ok")
            batch_errors = sum(1 for r in batch_results if isinstance(r, dict) and r.get("status") == "error")
            batch_exceptions = sum(1 for r in batch_results if not isinstance(r, dict))
            batch_inserted = sum(r.get("inserted", 0) for r in batch_results if isinstance(r, dict))
            batch_zero_tweets = sum(1 for r in batch_results if isinstance(r, dict) and r.get("status") == "ok" and r.get("inserted", 0) == 0)
            
            print(f"   Completed in {batch_duration:.1f}s")
            print(f"   Success: {batch_success}/{len(batch)} | Errors: {batch_errors} | Exceptions: {batch_exceptions}")
            print(f"   Inserted: {batch_inserted} tweets | Zero results: {batch_zero_tweets}")
            print(f"   Progress: {len(results)}/{len(tasks)} ({len(results)/len(tasks)*100:.1f}%)")
            
            # Time estimate
            if len(results) < len(tasks):
                elapsed = (datetime.now() - start_time).total_seconds()
                remaining_batches = total_batches - batch_num
                avg_batch_time = elapsed / batch_num
                eta_seconds = remaining_batches * avg_batch_time
                print(f"   ⏳ ETA: {eta_seconds/60:.1f} minutes")
        
        # Process results
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        total_inserted = 0
        successful_chunks = 0
        failed_chunks = 0
        stock_summaries = {}
        
        for result in results:
            if isinstance(result, Exception):
                failed_chunks += 1
                continue
            
            if isinstance(result, dict):
                stock = result.get("stock", "unknown")
                
                if stock not in stock_summaries:
                    stock_summaries[stock] = {"inserted": 0, "successful": 0, "failed": 0}
                
                if result.get("status") == "ok":
                    successful_chunks += 1
                    inserted = result.get("inserted", 0)
                    total_inserted += inserted
                    stock_summaries[stock]["inserted"] += inserted
                    stock_summaries[stock]["successful"] += 1
                else:
                    failed_chunks += 1
                    stock_summaries[stock]["failed"] += 1
        
        # Final summary
        print(f"\n{'='*60}")
        print("COLLECTION STOPPED" if shutdown else "COLLECTION COMPLETE")
        print(f"{'='*60}")
        print(f"Duration: {duration/60:.1f} minutes ({duration:.1f} seconds)")
        print(f"Total tweets: {total_inserted}")
        print(f"Successful chunks: {successful_chunks}/{len(tasks)}")
        print(f"Failed chunks: {failed_chunks}/{len(tasks)}")
        print(f"{'='*60}\n")
        
        return {
            **(shutdown or {"status": "completed"}),
            "execution_time_minutes": round(duration / 60, 2),
            "execution_time_seconds": round(duration, 2),
            "total_tweets_inserted": total_inserted,
            "total_stocks": len(all_stocks),
            "total_chunks": len(chunks),
            "total_tasks": len(tasks),
            "successful_chunks": successful_chunks,
            "failed_chunks": failed_chunks,
            "success_rate": round((successful_chunks / len(tasks)) * 100, 2) if tasks else 0,
            "stock_summaries": stock_summaries,
            "stocks_processed": list(stock_summaries) if shutdown else all_stocks,
            **({"skipped_chunks": len(tasks) - len(results)} if shutdown else {}),
            "date_range": f"{START_DATE} to {END_DATE}"
        }
        
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ============================================================================
# Fetching sentiment using Reddit-Fetch
# ============================================================================

async def get_reddit_instance():
    """
    Initialize Reddit API instance
    """
    try:
        validate_reddit_config()
        reddit = asyncpraw.Reddit(
            client_id=REDDIT_CONFIG["client_id"],
            client_secret=REDDIT_CONFIG["client_secret"],
            user_agent=REDDIT_CONFIG["user_agent"]
        )
        return reddit
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Reddit authentication failed: {str(e)}")

@router.post("/fetch-reddit-subreddit-posts")
async def fetch_reddit_subreddit_posts(
    ticker: str,
    subreddit_name: str, 
    limit: int = 1000, 
    sort_by: str = "hot",
    time_filter: str = "all"
):
    """
    Fetch posts from a specific subreddit for sentiment analysis
    
    Parameters:
    - ticker: Stock ticker symbol (e.g., 'AAPL')
    - subreddit_name: Name of subreddit (e.g., 'stocks', 'investing')
    - limit: Number of posts to fetch (default: 100)
    - sort_by: Sort method - 'hot', 'new', 'top', 'rising' (default: 'hot')
    - time_filter: For 'top' sort - 'hour', 'day', 'week', 'month', 'year', 'all' (default: 'all')
    """
    reddit = None
    try:
        reddit = await get_reddit_instance()
        result = await fetch_and_insert_reddit_posts(
            reddit_instance=reddit,
            ticker=ticker,
            subreddit_name=subreddit_name,
            limit=limit,
            sort_by=sort_by,
            time_filter=time_filter
        )
        return result
    except Exception as e:
        return {"status": "error", "message": str(e)}
    finally:
        if reddit:
            await reddit.close()


@router.post("/reddit-fetch-all-stocks")
async def reddit_fetch_all_stocks():
    """
    Fetch Reddit posts for ALL stocks from their associated subreddits
    Runs SEQUENTIALLY due to harsh Reddit API rate limits
    """
    try:
        # Configuration
        LIMIT_PER_SUBREDDIT = 1000000000  # Posts per subreddit
        SORT_BY = "top"  # Use 'top' to get most relevant posts
        TIME_FILTER = "all"  # Get posts from all time
        
        # Build list of tasks: (ticker, subreddit) pairs
        tasks_data = []
        for ticker, subreddit_list in subreddits.items():
            for subreddit_name in subreddit_list:
                tasks_data.append((ticker, subreddit_name))
        
        # Log initialization
        print(f"\n{'='*60}")
        print(f"STARTING SEQUENTIAL REDDIT COLLECTION")
        print(f"{'='*60}")
        print(f"Total ticker-subreddit pairs: {len(tasks_data)}")
        print(f"Posts per subreddit: {LIMIT_PER_SUBREDDIT}")
        print(f"Sort by: {SORT_BY}")

        print(f"{'='*60}\n")
        
        start_time = datetime.now()
        
        # Create Reddit instance (reuse for all requests)
        reddit = await get_reddit_instance()
        
        # Process sequentially
        results = []
        total_inserted = 0
        successful_pairs = 0
        failed_pairs = 0
        ticker_summaries = {}
        
        for idx, (ticker, subreddit_name) in enumerate(tasks_data, 1):
            print(f"\n[{idx}/{len(tasks_data)}] Processing {ticker} from r/{subreddit_name}...")
            
            try:
                result = await fetch_and_insert_reddit_posts(
                    reddit_instance=reddit,
                    ticker=ticker,
                    subreddit_name=subreddit_name,
                    limit=LIMIT_PER_SUBREDDIT,
                    sort_by=SORT_BY,
                    time_filter=TIME_FILTER
                )
                
                # Log results
                inserted = result.get("inserted", 0)
                status = result.get("status")
                
                if status == "ok" and isinstance(inserted, int) and inserted > 0:
                    print(f"✅ {ticker} [r/{subreddit_name}]: {inserted} posts")
                    successful_pairs += 1
                    total_inserted += inserted
                elif status == "ok" and inserted == 0:
                    print(f"⚠️  {ticker} [r/{subreddit_name}]: 0 posts found")
                    successful_pairs += 1
                else:
                    msg = result.get("message", "Unknown error")
                    print(f"❌ {ticker} [r/{subreddit_name}]: {msg}")
                    failed_pairs += 1
                
                # Update ticker summaries
                if ticker not in ticker_summaries:
                    ticker_summaries[ticker] = {"inserted": 0, "successful": 0, "failed": 0, "subreddits": []}
                
                if status == "ok":
                    ticker_summaries[ticker]["inserted"] += inserted
                    ticker_summaries[ticker]["successful"] += 1
                    ticker_summaries[ticker]["subreddits"].append(subreddit_name)
                else:
                    ticker_summaries[ticker]["failed"] += 1
                
                results.append({
                    "ticker": ticker,
                    "subreddit": subreddit_name,
                    "status": status,
                    "inserted": inserted,
                    "message": result.get("message", "")
                })
                
            except Exception as e:
                print(f"💥 {ticker} [r/{subreddit_name}]: EXCEPTION - {str(e)}")
                failed_pairs += 1
                
                if ticker not in ticker_summaries:
                    ticker_summaries[ticker] = {"inserted": 0, "successful": 0, "failed": 0, "subreddits": []}
                ticker_summaries[ticker]["failed"] += 1
                
                results.append({
                    "ticker": ticker,
                    "subreddit": subreddit_name,
                    "status": "error",
                    "inserted": 0,
                    "message": str(e)
                })
            
            # Progress update
            elapsed = (datetime.now() - start_time).total_seconds()
            avg_time_per_pair = elapsed / idx
            remaining = len(tasks_data) - idx
            eta_seconds = remaining * avg_time_per_pair
            
            print(f"📊 Progress: {idx}/{len(tasks_data)} ({idx/len(tasks_data)*100:.1f}%) | Total posts: {total_inserted}")
            print(f"⏳ ETA: {eta_seconds/60:.1f} minutes")
        
        # Close Reddit instance
        await reddit.close()
        
        # Final summary
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        print(f"\n{'='*60}")
        print(f"REDDIT COLLECTION COMPLETE")
        print(f"{'='*60}")
        print(f"Duration: {duration/60:.1f} minutes ({duration:.1f} seconds)")
        print(f"Total posts: {total_inserted}")
        print(f"Successful pairs: {successful_pairs}/{len(tasks_data)}")
        print(f"Failed pairs: {failed_pairs}/{len(tasks_data)}")
        print(f"{'='*60}\n")
        
        return {
            "status": "completed",
            "execution_time_minutes": round(duration / 60, 2),
            "execution_time_seconds": round(duration, 2),
            "total_posts_inserted": total_inserted,
            "total_pairs": len(tasks_data),
            "successful_pairs": successful_pairs,
            "failed_pairs": failed_pairs,
            "success_rate": round((successful_pairs / len(tasks_data)) * 100, 2) if tasks_data else 0,
            "ticker_summaries": ticker_summaries
        }
        
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.get("/reddit-test-connection")
async def reddit_test_connection():
    """Test Reddit API connection"""
    reddit = None
    try:
        reddit = await get_reddit_instance()
        # Test by fetching a post from r/test
        subreddit = await reddit.subreddit("test")
        async for post in subreddit.hot(limit=1):
            pass  # Just testing connection
        return {
            "status": "ok", 
            "message": "✅ Connected to Reddit API",
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}
    finally:
        if reddit:
            await reddit.close()