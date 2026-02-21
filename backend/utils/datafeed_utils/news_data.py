import json
import os
import warnings
import asyncio
from datetime import datetime
from typing import List, Dict, Optional
import requests
import finnhub
from pymongo import UpdateOne
from polygon import RESTClient
from polygon.rest.models import TickerNews
from db.connection import get_mongo_db, get_mongo_client

warnings.filterwarnings("ignore")

# API keys from environment variables
finnhub_api_key = os.getenv("FINNHUB_API_KEY")
polygon_api_key = os.getenv("POLYGON_API_KEY")
financialdatasets_api_key = os.getenv("FINANCIALDATASETS_API_KEY")

# Initialize clients
finnhub_client = finnhub.Client(api_key=finnhub_api_key) if finnhub_api_key else None
polygon_client = RESTClient(polygon_api_key) if polygon_api_key else None


async def fetch_finnhub_news(ticker: str, from_date: str, to_date: str) -> List[Dict]:
    """
    Fetch news data from Finnhub API.
    
    Args:
        ticker: Stock ticker symbol (e.g., 'AAPL')
        from_date: Start date in YYYY-MM-DD format
        to_date: End date in YYYY-MM-DD format
    
    Returns:
        List of news articles as dictionaries
    """
    if not finnhub_client:
        raise Exception("Finnhub API key not configured")
    
    try:
        news_data = finnhub_client.company_news(ticker, _from=from_date, to=to_date)
        
        # Format the data for consistency
        formatted_news = []
        for article in news_data:
            formatted_article = {
                'source': 'finnhub',
                'ticker': ticker,
                'id': article.get('id'),
                'title': article.get('headline'),
                'summary': article.get('summary'),
                'url': article.get('url'),
                'published_utc': datetime.fromtimestamp(article.get('datetime', 0)).isoformat() if article.get('datetime') else None,
                'image_url': article.get('image'),
                'category': article.get('category'),
                'source_name': article.get('source'),
                'related_tickers': article.get('related', []),
                'raw_data': article
            }
            formatted_news.append(formatted_article)
        
        return formatted_news
    
    except Exception as e:
        raise Exception(f"Error fetching Finnhub news for {ticker}: {str(e)}")

async def test_polygon_direct(ticker: str = "AAPL", published_date: str = "2025-09-03") -> dict:
    """
    Direct test of Polygon API to debug issues
    """
    if not polygon_client:
        return {"error": "Polygon API key not configured"}
    
    try:
        print(f"Testing Polygon API for {ticker} on {published_date}")
        
        # Test with minimal parameters first
        news_iterator = polygon_client.list_ticker_news(
            ticker=ticker,
            published_utc=published_date,
            limit=1  # Start with just 1
        )
        
        news_list = []
        count = 0
        
        for article in news_iterator:
            print(f"Article {count}: {type(article)} - {getattr(article, 'title', 'No title')}")
            news_list.append({
                'title': getattr(article, 'title', None),
                'id': getattr(article, 'id', None),
                'published_utc': getattr(article, 'published_utc', None),
                'article_url': getattr(article, 'article_url', None)
            })
            count += 1
            if count >= 1:  # Limit to 1 for testing
                break
        
        return {
            "success": True,
            "count": len(news_list),
            "articles": news_list
        }
        
    except Exception as e:
        return {"error": f"Polygon test failed: {str(e)}"}

async def fetch_polygon_news(ticker: str, published_date: str, limit: int = 10) -> List[Dict]:
    """
    Fetch news data from Polygon.io API.
    
    Args:
        ticker: Stock ticker symbol (e.g., 'AAPL')
        published_date: Date in YYYY-MM-DD format
        limit: Maximum number of articles to fetch
    
    Returns:
        List of news articles as dictionaries
    """
    if not polygon_client:
        raise Exception("Polygon API key not configured")
    
    def _fetch_sync():
        """Synchronous fetch to run in thread pool"""
        try:
            news = []
            
            # Get the news iterator from Polygon API
            news_iterator = polygon_client.list_ticker_news(
                ticker=ticker,
                published_utc=published_date,
                order="asc",
                limit=limit,
                sort="published_utc"
            )
            
            # Check if the iterator is None
            if news_iterator is None:
                print(f"No news data returned from Polygon API for {ticker} on {published_date}")
                return []
            
            # Iterate through the results
            try:
                for n in news_iterator:
                    if n is not None:
                        news.append(n)
                        print(f"Found article: {getattr(n, 'title', 'No title')}")
            except Exception as iter_error:
                print(f"Error iterating through Polygon news: {iter_error}")
                return []
            
            print(f"Found {len(news)} news articles for {ticker}")
            return news
            
        except Exception as e:
            raise Exception(f"Error fetching Polygon news for {ticker}: {str(e)}")
    
    # Run the synchronous fetch in a thread pool
    import concurrent.futures
    loop = asyncio.get_event_loop()
    with concurrent.futures.ThreadPoolExecutor() as executor:
        news = await loop.run_in_executor(executor, _fetch_sync)
    
    # Format the data for consistency
    formatted_news = []
    for article in news:
        if isinstance(article, TickerNews):
            # Extract insights if available, but only for the requested ticker
            insights_data = None
            if hasattr(article, 'insights') and article.insights:
                insights_data = []
                for insight in article.insights:
                    # Only include insights for the requested ticker
                    insight_ticker = getattr(insight, 'ticker', None)
                    if insight_ticker and insight_ticker.upper() == ticker.upper():
                        insight_item = {
                            'ticker': insight_ticker,
                            'sentiment': getattr(insight, 'sentiment', None),
                            'sentiment_reasoning': getattr(insight, 'sentiment_reasoning', None)
                        }
                        insights_data.append(insight_item)
                
                # Set to None if no insights match the ticker
                if not insights_data:
                    insights_data = None
            
            formatted_article = {
                'source': 'polygon',
                'ticker': ticker,
                'id': article.id,
                'title': article.title,
                'summary': getattr(article, 'description', None),
                'url': article.article_url,
                'published_utc': article.published_utc,
                'image_url': getattr(article, 'image_url', None),
                'author': getattr(article, 'author', None),
                'publisher': getattr(article.publisher, 'name', None) if hasattr(article, 'publisher') and article.publisher else None,
                'tickers': getattr(article, 'tickers', []),
                'keywords': getattr(article, 'keywords', []),
                'insights': insights_data
                # Removed raw_data to reduce document size
            }
            formatted_news.append(formatted_article)
    
    return formatted_news

async def fetch_all_news(ticker: str, from_date: str, to_date: Optional[str] = None, limit: int = 10) -> Dict[str, List[Dict]]:
    """
    Fetch news from both Finnhub and Polygon.io.
    
    Args:
        ticker: Stock ticker symbol
        from_date: Start date in YYYY-MM-DD format
        to_date: End date in YYYY-MM-DD format (for Finnhub)
        limit: Number of articles to fetch from Polygon
    
    Returns:
        Dictionary with news from both sources
    """
    results = {
        'finnhub_news': [],
        'polygon_news': [],
        'ticker': ticker,
        'fetch_date': datetime.now().isoformat()
    }
    
    # Fetch from Finnhub
    try:
        if to_date:
            results['finnhub_news'] = await fetch_finnhub_news(ticker, from_date, to_date)
    except Exception as e:
        print(f"Finnhub fetch error: {e}")
    
    # Fetch from Polygon (using from_date as published_date)
    try:
        results['polygon_news'] = await fetch_polygon_news(ticker, from_date, limit)
    except Exception as e:
        print(f"Polygon fetch error: {e}")
    
    return results

async def insert_news_data(data: Dict):
    """Insert news data into MongoDB."""
    db = get_mongo_db()
    if db is None:
        raise Exception("MongoDB not connected")
    
    collection = db.news
    
    # Insert with ticker and fetch_date as unique identifier
    filter_criteria = {
        "ticker": data["ticker"],
        "fetch_date": data["fetch_date"]
    }
    
    await collection.update_one(
        filter_criteria,
        {"$set": data},
        upsert=True
    )

async def get_news_for_ticker(ticker: str, from_date: str, to_date: Optional[str] = None, limit: int = 10) -> Dict[str, List[Dict]]:
    """
    Main function to fetch news data for a ticker and optionally store in database.
    
    Args:
        ticker: Stock ticker symbol
        from_date: Start date in YYYY-MM-DD format
        to_date: End date in YYYY-MM-DD format (optional, for Finnhub)
        limit: Number of articles to fetch from Polygon
    
    Returns:
        Combined news data from both sources
    """
    news_data = await fetch_all_news(ticker, from_date, to_date, limit)
    
    # Optionally store in database
    try:
        await insert_news_data(news_data)
    except Exception as e:
        print(f"Database insert error: {e}")
    
    return news_data

async def get_finnhub_news_for_ticker(ticker: str, from_date: str, to_date: str) -> Dict:
    """
    Fetch news data from Finnhub only and store in database.
    
    Args:
        ticker: Stock ticker symbol
        from_date: Start date in YYYY-MM-DD format
        to_date: End date in YYYY-MM-DD format
    
    Returns:
        Finnhub news data
    """
    try:
        finnhub_news = await fetch_finnhub_news(ticker, from_date, to_date)
        
        data = {
            'source': 'finnhub_only',
            'ticker': ticker,
            'fetch_date': datetime.now().isoformat(),
            'from_date': from_date,
            'to_date': to_date,
            'news_data': finnhub_news,
            'count': len(finnhub_news)
        }
        
        # Store in database
        db = get_mongo_db()
        collection = db.news
        filter_criteria = {
            "ticker": ticker,
            "source": "finnhub_only",
            # "from_date": from_date,
            # "to_date": to_date
        }
        
        await collection.update_one(
            filter_criteria,
            {"$set": data},
            upsert=True
        )
        
        return data
    
    except Exception as e:
        raise Exception(f"Error fetching Finnhub news for {ticker}: {str(e)}")

async def get_polygon_news_for_ticker(ticker: str, published_date: str, limit: int = 10) -> Dict:
    """
    Fetch news data from Polygon.io for a single date and store in database.
    
    Args:
        ticker: Stock ticker symbol
        published_date: Date in YYYY-MM-DD format
        limit: Maximum number of articles to fetch
    
    Returns:
        Polygon news data
    """
    try:
        polygon_news = await fetch_polygon_news(ticker, published_date, limit)
        print(f"fetch_polygon_news returned: {type(polygon_news)}, length: {len(polygon_news) if polygon_news else 'None'}")
        
        if polygon_news is None:
            polygon_news = []
            
        data = {
            'source': 'polygon_only',
            'ticker': ticker,
            'fetch_date': datetime.now().isoformat(),
            'published_date': published_date,
            'limit': limit,
            'news_data': polygon_news,
            'count': len(polygon_news)
        }
        
        # Store in database
        db = get_mongo_db()
        if db is None:
            print("Warning: MongoDB not connected, skipping database storage")
            return data
            
        collection = db.news
        filter_criteria = {
            "ticker": ticker,
            "source": "polygon_only",
            "published_date": published_date
        }
        
        await collection.update_one(
            filter_criteria,
            {"$set": data},
            upsert=True
        )
        
        print(f"Successfully stored {len(polygon_news)} articles for {ticker} in MongoDB")
        return data
    
    except Exception as e:
        raise Exception(f"Error fetching Polygon news for {ticker}: {str(e)}")


async def get_polygon_news_date_range(ticker: str, start_date: str, end_date: str, limit: int = 10) -> Dict:
    """
    Fetch news data from Polygon.io for a date range and store in database.
    Since Polygon API only supports fetching news day by day, this function
    iterates through each day in the range and collects all news.
    
    Args:
        ticker: Stock ticker symbol (e.g., 'AAPL')
        start_date: Start date in YYYY-MM-DD format
        end_date: End date in YYYY-MM-DD format
        limit: Maximum number of articles to fetch per day (default: 10)
    
    Returns:
        Dictionary containing all news data across the date range
    """
    from datetime import datetime, timedelta
    
    try:
        # Parse dates
        start = datetime.strptime(start_date, '%Y-%m-%d')
        end = datetime.strptime(end_date, '%Y-%m-%d')
        
        if start > end:
            raise Exception("start_date must be before or equal to end_date")
        
        # Collect all news across the date range
        all_news = []
        dates_processed = []
        total_articles = 0
        
        print(f"Fetching Polygon news for {ticker} from {start_date} to {end_date}")
        
        # Create list of all dates in range
        date_list = []
        current_date = start
        while current_date <= end:
            date_list.append(current_date.strftime('%Y-%m-%d'))
            current_date += timedelta(days=1)
        
        # Fetch dates sequentially (not concurrently) to respect rate limits
        results = []
        for idx, date_str in enumerate(date_list):
            try:
                print(f"Processing date {idx+1}/{len(date_list)}: {date_str}")
                daily_news = await fetch_polygon_news(ticker, date_str, limit)
                
                if daily_news:
                    print(f"  Found {len(daily_news)} articles for {date_str}")
                    results.append((date_str, daily_news, None))
                else:
                    print(f"  No articles found for {date_str}")
                    results.append((date_str, [], None))
                
                # Add delay between dates to respect rate limits
                if idx < len(date_list) - 1:
                    import time
                    time.sleep(0.5)  # 500ms delay between dates
                    
            except Exception as e:
                error_msg = str(e)
                print(f"  Error fetching news for {date_str}: {error_msg}")
                results.append((date_str, [], error_msg))
                
                # Wait longer after errors
                if '429' in error_msg:
                    print(f"  Rate limited, waiting 30 seconds...")
                    import time
                    time.sleep(30)
                else:
                    import time
                    time.sleep(2)
        
        # Process results
        for result in results:
            if isinstance(result, tuple):
                date_str, daily_news, error = result
                if error is None and daily_news:
                    all_news.extend(daily_news)
                    dates_processed.append(date_str)
                    total_articles += len(daily_news)
        
        # Store in database - each article as separate document
        db = get_mongo_db()
        if db is None:
            print("Warning: MongoDB not connected, skipping database storage")
            return {
                'source': 'polygon_range',
                'ticker': ticker,
                'fetch_date': datetime.now().isoformat(),
                'start_date': start_date,
                'end_date': end_date,
                'count': len(all_news),
                'days_count': len(dates_processed)
            }
        
        collection = db.news
        
        # Store articles using bulk operations for better performance
        articles_inserted = 0
        articles_updated = 0
        
        if all_news:
            bulk_operations = [
                UpdateOne(
                    {"ticker": article['ticker'], "id": article['id']},
                    {"$set": {**article, 'fetch_date': datetime.now().isoformat(), 'date_range': {'start_date': start_date, 'end_date': end_date}}},
                    upsert=True
                )
                for article in all_news
            ]
            
            result = await collection.bulk_write(bulk_operations, ordered=False)
            articles_inserted = result.upserted_count
            articles_updated = result.modified_count
        
        print(f"✅ Stored {articles_inserted} new + {articles_updated} updated = {total_articles} articles for {ticker}")
        
        # Return summary
        return {
            'source': 'polygon_range',
            'ticker': ticker,
            'fetch_date': datetime.now().isoformat(),
            'start_date': start_date,
            'end_date': end_date,
            'count': len(all_news),
            'days_count': len(dates_processed),
            'articles_inserted': articles_inserted,
            'articles_updated': articles_updated
        }
        
    except Exception as e:
        raise Exception(f"Error fetching Polygon news range for {ticker}: {str(e)}")

