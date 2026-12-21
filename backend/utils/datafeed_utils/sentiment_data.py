import asyncpg
import httpx
import os
import asyncio
from datetime import datetime, timezone
from db.connection import get_pg_pool
# Twitter API configuration
API_URL = "https://api.twitterapi.io/twitter/tweet/advanced_search"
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

async def fetch_and_insert_tweets(query: str, start_date: str, end_date: str, max_results: int = 25, ticker: str | None = None):
    """
    Fetch tweets for a query within date range and insert into PostgreSQL
    
    Args:
        query: Search query/ticker symbol
        start_date: Start date in YYYY-MM-DD format
        end_date: End date in YYYY-MM-DD format  
        max_results: Maximum number of tweets to fetch (default: 30)
        ticker: Stock ticker symbol without $ (e.g., 'AAPL')
    
    Returns:
        dict: Status and insertion results
    """

    pool = get_pg_pool()
    if pool is None:
        return {"status": "error", "message": "Database connection not initialized"}


    try:
        API_KEY = os.getenv("TWITTER_API_KEY")
        if not API_KEY:
            return {"status": "error", "message": "Twitter API key not configured"}
            
        headers = {"x-api-key": API_KEY}
        all_tweets = []
        cursor = ""
        
        # Create async HTTP client
        async with httpx.AsyncClient(timeout=30.0) as client:
            # Paginate through results until we have enough or no more pages
            while len(all_tweets) < max_results:
                params = {"query": f"{query} since:{start_date} until:{end_date}", "cursor": cursor}
                
                # Retry logic for rate limits (429 errors)
                max_retries = 3
                for attempt in range(max_retries):
                    response = await client.get(API_URL, headers=headers, params=params)
                    
                    if response.status_code == 410:
                        try:
                            problem = response.json()
                        except ValueError:
                            problem = None
                        if isinstance(problem, dict) and problem.get("code") == "service_discontinued":
                            return {
                                "status": "error",
                                "code": "service_discontinued",
                                "message": "TwitterAPI.io search has permanently shut down (HTTP 410).",
                            }

                    if response.status_code == 429:
                        # Rate limited - wait and retry with exponential backoff
                        if attempt < max_retries - 1:
                            wait_time = 2 ** attempt  # 1s, 2s, 4s
                            await asyncio.sleep(wait_time)
                            continue
                        else:
                            return {"status": "error", "message": f"Rate limited after {max_retries} retries"}
                    
                    if response.status_code != 200:
                        return {"status": "error", "message": f"API request failed: {response.status_code}"}
                    
                    # Success - break retry loop
                    break

                data = response.json()
                tweets = data.get("tweets", [])
                
                if not tweets:
                    break
                
                all_tweets.extend(tweets)
                
                # Check if there are more pages
                if not data.get("has_next_page", False):
                    break
                
                cursor = data.get("next_cursor", "")
                if not cursor:
                    break
        
        # Limit to requested amount
        all_tweets = all_tweets[:max_results]
        
        if not all_tweets:
            return {"status": "ok", "inserted": 0, "message": "No tweets found."}

        

        # OPTIMIZATION: Pre-process all tweets and filter out invalid ones
        valid_tweets = []
        for t in all_tweets:
            created_at = normalize_created_at(t.get("createdAt"))
            if created_at is not None and t.get("id"):
                valid_tweets.append({
                    'id': int(t.get("id", 0)),
                    'ticker': ticker,
                    'text': t.get("text"),
                    'createdAt': created_at,
                    'lang': t.get("lang"),
                    'likeCount': t.get("likeCount"),
                    'retweetCount': t.get("retweetCount"),
                    'replyCount': t.get("replyCount"),
                    'quoteCount': t.get("quoteCount"),
                    'viewCount': t.get("viewCount"),
                    'bookmarkCount': t.get("bookmarkCount"),
                    'userName': t.get("author", {}).get("userName"),
                    'name': t.get("author", {}).get("name"),
                    'followers': t.get("author", {}).get("followers"),
                    'following': t.get("author", {}).get("following"),
                    'statusesCount': t.get("author", {}).get("statusesCount"),
                    'mediaCount': t.get("author", {}).get("mediaCount"),
                    'isAutomated': t.get("author", {}).get("isAutomated")
                })

        async with pool.acquire() as conn:
            if not valid_tweets:
                return {"status": "ok", "inserted": 0, "message": "No valid tweets found."}

            # OPTIMIZATION: Batch insert using executemany (much faster than individual inserts)
            try:
                inserted_count = await conn.executemany(
                    """
                    INSERT INTO tweets 
                    (id, ticker, text, createdAt, lang, likeCount, retweetCount, replyCount, quoteCount, viewCount, bookmarkCount,
                    userName, name, followers, following, statusesCount, mediaCount, isAutomated)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18)
                    ON CONFLICT (id) DO NOTHING;
                    """,
                    [(
                        t['id'], t['ticker'], t['text'], t['createdAt'], t['lang'], t['likeCount'], 
                        t['retweetCount'], t['replyCount'], t['quoteCount'], t['viewCount'],
                        t['bookmarkCount'], t['userName'], t['name'], t['followers'],
                        t['following'], t['statusesCount'], t['mediaCount'], t['isAutomated']
                    ) for t in valid_tweets]
                )
                # executemany returns command tag, parse the count
                inserted_count = len(valid_tweets)  # Approximate since ON CONFLICT might skip some
                
            except Exception as batch_e:
                print(f"Batch insert failed, falling back to individual inserts: {batch_e}")
                # Fallback to individual inserts if batch fails
                inserted_count = 0
                for t in valid_tweets:
                    try:
                        await conn.execute(
                            """
                            INSERT INTO tweets 
                            (id, ticker, text, createdAt, lang, likeCount, retweetCount, replyCount, quoteCount, viewCount, bookmarkCount,
                            userName, name, followers, following, statusesCount, mediaCount, isAutomated)
                            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18)
                            ON CONFLICT (id) DO NOTHING;
                            """,
                            t['id'], t['ticker'], t['text'], t['createdAt'], t['lang'], t['likeCount'],
                            t['retweetCount'], t['replyCount'], t['quoteCount'], t['viewCount'],
                            t['bookmarkCount'], t['userName'], t['name'], t['followers'],
                            t['following'], t['statusesCount'], t['mediaCount'], t['isAutomated']
                        )
                        inserted_count += 1
                    except Exception as inner_e:
                        print(f"Skipped tweet {t['id']}: {inner_e}")

            # Connection automatically released when exiting 'async with pool.acquire()' context
            return {"status": "ok", "inserted": inserted_count}

    except Exception as e:
        return {"status": "error", "message": str(e)}


async def fetch_and_insert_reddit_posts(
    reddit_instance,
    ticker: str,
    subreddit_name: str,
    limit: int = 1000,
    sort_by: str = "hot",
    time_filter: str = "all"
):
    """
    Fetch Reddit posts from a subreddit and insert into PostgreSQL
    
    Args:
        reddit_instance: Authenticated asyncpraw Reddit instance
        ticker: Stock ticker symbol (e.g., 'AAPL')
        subreddit_name: Name of subreddit (e.g., 'stocks', 'investing')
        limit: Number of posts to fetch (default: 1000)
        sort_by: Sort method - 'hot', 'new', 'top', 'rising' (default: 'hot')
        time_filter: For 'top' sort - 'hour', 'day', 'week', 'month', 'year', 'all' (default: 'all')
    
    Returns:
        dict: Status and insertion results
    """
    try:
        pool = get_pg_pool()
        if pool is None:
            return {"status": "error", "message": "Database connection not initialized"}
        
        subreddit = await reddit_instance.subreddit(subreddit_name)
        
        # Get posts based on sort method
        if sort_by == "hot":
            posts = subreddit.hot(limit=limit)
        elif sort_by == "new":
            posts = subreddit.new(limit=limit)
        elif sort_by == "top":
            posts = subreddit.top(time_filter=time_filter, limit=limit)
        elif sort_by == "rising":
            posts = subreddit.rising(limit=limit)
        else:
            posts = subreddit.hot(limit=limit)

        # OPTIMIZATION: Collect all posts first, then batch insert
        valid_posts = []
        async for post in posts:
            try:
                created_utc = datetime.fromtimestamp(post.created_utc, tz=timezone.utc).replace(tzinfo=None)
                
                valid_posts.append({
                    'id': post.id,
                    'ticker': ticker,
                    'title': post.title,
                    'text': post.selftext,
                    'url': post.url,
                    'subreddit': str(post.subreddit),
                    'author': str(post.author) if post.author else None,
                    'score': post.score,
                    'upvote_ratio': post.upvote_ratio,
                    'num_comments': post.num_comments,
                    'created_utc': created_utc,
                    'permalink': post.permalink,
                    'is_self': post.is_self,
                    'is_video': getattr(post, 'is_video', False),
                    'over_18': post.over_18,
                    'spoiler': getattr(post, 'spoiler', False),
                    'locked': getattr(post, 'locked', False),
                    'stickied': getattr(post, 'stickied', False),
                    'archived': getattr(post, 'archived', False)
                })
            except Exception as inner_e:
                print(f"Skipped Reddit post during collection: {inner_e}")
                continue

        if not valid_posts:
            return {"status": "ok", "inserted": 0, "message": "No valid posts found."}

    
        async with pool.acquire() as conn:
            try:
                await conn.executemany(
                    """
                    INSERT INTO reddit_posts 
                    (id, ticker, title, text, url, subreddit, author, score, upvote_ratio, num_comments, 
                     created_utc, permalink, is_self, is_video, over_18, spoiler, locked, stickied, archived)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18, $19)
                    ON CONFLICT (id) DO NOTHING;
                    """,
                    [(
                        p['id'], p['ticker'], p['title'], p['text'], p['url'], p['subreddit'],
                        p['author'], p['score'], p['upvote_ratio'], p['num_comments'],
                        p['created_utc'], p['permalink'], p['is_self'], p['is_video'],
                        p['over_18'], p['spoiler'], p['locked'], p['stickied'], p['archived']
                    ) for p in valid_posts]
                )
                inserted_count = len(valid_posts)  # Approximate since ON CONFLICT might skip some
                
            except Exception as batch_e:
                print(f"Batch insert failed, falling back to individual inserts: {batch_e}")
                # Fallback to individual inserts if batch fails
                inserted_count = 0
                for p in valid_posts:
                    try:
                        await conn.execute(
                            """
                            INSERT INTO reddit_posts 
                            (id, ticker, title, text, url, subreddit, author, score, upvote_ratio, num_comments, 
                             created_utc, permalink, is_self, is_video, over_18, spoiler, locked, stickied, archived)
                            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18, $19)
                            ON CONFLICT (id) DO NOTHING;
                            """,
                            p['id'], p['ticker'], p['title'], p['text'], p['url'], p['subreddit'],
                            p['author'], p['score'], p['upvote_ratio'], p['num_comments'],
                            p['created_utc'], p['permalink'], p['is_self'], p['is_video'],
                            p['over_18'], p['spoiler'], p['locked'], p['stickied'], p['archived']
                        )
                        inserted_count += 1
                    except Exception as inner_e:
                        print(f"Skipped Reddit post {p['id']}: {inner_e}")

        return {"status": "ok", "inserted": inserted_count}
        
    except Exception as e:
        return {"status": "error", "message": str(e)}