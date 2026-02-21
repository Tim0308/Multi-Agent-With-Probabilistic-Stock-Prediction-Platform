-- OHLCV table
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
);

-- Macro FRED data table (monthly)
CREATE TABLE IF NOT EXISTS fred_monthly (
    id SERIAL PRIMARY KEY,
    series_id TEXT NOT NULL,
    date DATE NOT NULL,
    value NUMERIC,
    UNIQUE(series_id, date)
);

-- Macro FRED data table (quarterly)
CREATE TABLE IF NOT EXISTS fred_quarterly (
    id SERIAL PRIMARY KEY,
    series_id TEXT NOT NULL,
    date DATE NOT NULL,
    value NUMERIC,
    UNIQUE(series_id, date)
);

-- Macro FRED data table (daily)
CREATE TABLE IF NOT EXISTS fred_daily (
    id SERIAL PRIMARY KEY,
    series_id TEXT NOT NULL,
    date DATE NOT NULL,
    value NUMERIC,
    UNIQUE(series_id, date)
);

-- sentiment table
CREATE TABLE IF NOT EXISTS tweets (
    id BIGINT PRIMARY KEY,
    ticker VARCHAR(10),
    text TEXT,
    createdAt TIMESTAMP,
    lang VARCHAR(10),
    likeCount INT,
    retweetCount INT,
    replyCount INT,
    quoteCount INT,
    viewCount INT,
    bookmarkCount INT,
    userName VARCHAR(255),
    name VARCHAR(255),
    followers INT,
    following INT,
    statusesCount INT,
    mediaCount INT,
    isAutomated BOOLEAN
);

-- Reddit posts table
CREATE TABLE IF NOT EXISTS reddit_posts (
    id TEXT PRIMARY KEY,
    ticker VARCHAR(10),
    title TEXT,
    text TEXT,
    url TEXT,
    subreddit VARCHAR(255),
    author VARCHAR(255),
    score INT,
    upvote_ratio NUMERIC,
    num_comments INT,
    created_utc TIMESTAMP,
    permalink TEXT,
    is_self BOOLEAN,
    is_video BOOLEAN,
    over_18 BOOLEAN,
    spoiler BOOLEAN,
    locked BOOLEAN,
    stickied BOOLEAN,
    archived BOOLEAN
);

-- Reddit comments table
CREATE TABLE IF NOT EXISTS reddit_comments (
    id TEXT PRIMARY KEY,
    body TEXT,
    author VARCHAR(255),
    score INT,
    created_utc TIMESTAMP,
    parent_id TEXT,
    link_id TEXT,
    subreddit VARCHAR(255),
    permalink TEXT,
    is_submitter BOOLEAN
);

-- ============================================================================
-- Performance Indexes
-- ============================================================================

-- OHLCV indexes (used heavily in backtesting and price lookups)
-- Note: Using ts directly instead of DATE(ts) to avoid IMMUTABLE function requirement
CREATE INDEX IF NOT EXISTS idx_ohlcv_ticker_ts ON ohlcv(ticker, ts);
CREATE INDEX IF NOT EXISTS idx_ohlcv_ts ON ohlcv(ts);
CREATE INDEX IF NOT EXISTS idx_ohlcv_ticker ON ohlcv(ticker);

-- FRED data indexes (queried with date ranges for economic analysis)
CREATE INDEX IF NOT EXISTS idx_fred_daily_series_date ON fred_daily(series_id, date);
CREATE INDEX IF NOT EXISTS idx_fred_monthly_series_date ON fred_monthly(series_id, date);
CREATE INDEX IF NOT EXISTS idx_fred_quarterly_series_date ON fred_quarterly(series_id, date);
CREATE INDEX IF NOT EXISTS idx_fred_daily_date ON fred_daily(date);
CREATE INDEX IF NOT EXISTS idx_fred_monthly_date ON fred_monthly(date);
CREATE INDEX IF NOT EXISTS idx_fred_quarterly_date ON fred_quarterly(date);

-- Tweets indexes (filtered by ticker and date in sentiment analysis)
CREATE INDEX IF NOT EXISTS idx_tweets_ticker_date ON tweets(ticker, createdAt);
CREATE INDEX IF NOT EXISTS idx_tweets_createdat ON tweets(createdAt);
CREATE INDEX IF NOT EXISTS idx_tweets_ticker ON tweets(ticker);

-- Reddit posts indexes (filtered by ticker and date)
CREATE INDEX IF NOT EXISTS idx_reddit_posts_ticker_date ON reddit_posts(ticker, created_utc);
CREATE INDEX IF NOT EXISTS idx_reddit_posts_created ON reddit_posts(created_utc);
CREATE INDEX IF NOT EXISTS idx_reddit_posts_ticker ON reddit_posts(ticker);

-- Reddit comments indexes (for comment lookups)
CREATE INDEX IF NOT EXISTS idx_reddit_comments_created ON reddit_comments(created_utc);
CREATE INDEX IF NOT EXISTS idx_reddit_comments_link_id ON reddit_comments(link_id);
