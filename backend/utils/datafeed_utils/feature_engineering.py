import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from typing import Dict, List, Tuple
import warnings
import asyncpg
from azure.storage.blob import BlobServiceClient
import json
import io
import os
import asyncio
import logging

warnings.filterwarnings('ignore')

# Get logger instance (configured in main.py)
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def compute_technical_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute technical indicators for a single ticker's DataFrame.
    
    Features include:
    - Log returns, SMA, EMA, RSI, MACD, Bollinger Bands
    - Volume features, volatility measures, ATR
    - Drawdown, cumulative returns, volume-backed momentum
    - Historical returns (return_1d, return_7d, return_14d, return_30d) - backward-looking features
    - Future returns (ret_1d, ret_7d, ret_14d, ret_30d) - forward-looking targets
    
    Args:
        df: DataFrame sorted by date for a single ticker
        
    Returns:
        DataFrame with additional feature columns and target columns
    """
    df = df.copy()
    
    # Log returns
    df['log_return'] = np.log(df['close'] / df['close'].shift(1))
    
    # Simple Moving Averages
    df['SMA_5'] = df['close'].rolling(window=5).mean()
    df['SMA_20'] = df['close'].rolling(window=20).mean()
    df['SMA_50'] = df['close'].rolling(window=50).mean()
    
    # Exponential Moving Averages
    df['EMA_12'] = df['close'].ewm(span=12, adjust=False).mean()
    df['EMA_26'] = df['close'].ewm(span=26, adjust=False).mean()
    
    # MACD
    df['MACD'] = df['EMA_12'] - df['EMA_26']
    df['MACD_signal'] = df['MACD'].ewm(span=9, adjust=False).mean()
    df['MACD_hist'] = df['MACD'] - df['MACD_signal']
    
    # RSI
    delta = df['close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / loss
    df['RSI'] = 100 - (100 / (1 + rs))
    
    # Bollinger Bands
    df['BB_middle'] = df['close'].rolling(window=20).mean()
    bb_std = df['close'].rolling(window=20).std()
    df['BB_upper'] = df['BB_middle'] + 2 * bb_std
    df['BB_lower'] = df['BB_middle'] - 2 * bb_std
    df['BB_width'] = (df['BB_upper'] - df['BB_lower']) / df['BB_middle']
    
    # Volume features
    df['volume_z'] = (df['volume'] - df['volume'].rolling(window=20).mean()) / df['volume'].rolling(window=20).std()
    df['volume_pct_change'] = df['volume'].pct_change().fillna(0)
    
    # Volume-backed momentum
    for window in [5, 20, 60]:
        price_momentum = df['log_return'].rolling(window).sum()
        corr = df['log_return'].rolling(window).corr(df['volume_pct_change'])
        df[f'vol_backed_momentum_{window}d'] = (corr * price_momentum).fillna(0)
    
    # Volatility (aligned with prediction horizons)
    df['volatility_5d'] = df['log_return'].rolling(window=5).std()
    df['volatility_7d'] = df['log_return'].rolling(window=7).std()
    df['volatility_20d'] = df['log_return'].rolling(window=20).std()
    df['volatility_30d'] = df['log_return'].rolling(window=30).std()
    
    # High-Low range
    df['high_low_range'] = (df['high'] - df['low']) / df['close']
    
    # ATR (Average True Range)
    df['high_low'] = df['high'] - df['low']
    df['high_close'] = np.abs(df['high'] - df['close'].shift(1))
    df['low_close'] = np.abs(df['low'] - df['close'].shift(1))
    df['true_range'] = df[['high_low', 'high_close', 'low_close']].max(axis=1)
    df['ATR'] = df['true_range'].rolling(window=14).mean()
    df.drop(columns=['high_low', 'high_close', 'low_close', 'true_range'], inplace=True)
    
    # Drawdown
    df['cummax'] = df['close'].cummax()
    df['drawdown'] = (df['close'] - df['cummax']) / df['cummax']
    df.drop(columns=['cummax'], inplace=True)
    
    # Cumulative returns (backward-looking momentum)
    df['cumulative_return_30d'] = df['log_return'].rolling(window=30).sum()
    
    # Historical returns (backward-looking features)
    # These are cumulative log returns over past periods
    df['return_1d'] = df['log_return']  # Same as log_return but explicit
    df['return_7d'] = df['log_return'].rolling(window=7).sum()
    df['return_14d'] = df['log_return'].rolling(window=14).sum()
    df['return_30d'] = df['log_return'].rolling(window=30).sum()
    
    # Price distance from moving averages (mean reversion signals)
    df['price_vs_SMA20'] = (df['close'] - df['SMA_20']) / df['SMA_20']
    df['price_vs_SMA50'] = (df['close'] - df['SMA_50']) / df['SMA_50']
    
    # Trend strength (momentum regime detection)
    df['trend_strength'] = (df['SMA_5'] - df['SMA_50']) / df['SMA_50']
    
    # Order flow approximation (intraday buying/selling pressure)
    # Avoid division by zero when high == low (rare but possible)
    high_low_diff = df['high'] - df['low']
    df['buyer_pressure'] = np.where(
        high_low_diff > 0,
        (df['close'] - df['low']) / high_low_diff,
        0.5  # Neutral when no range
    )
    
    # Future returns (forward-looking targets)
    # Both methods are equivalent: log(P_t+n / P_t) = sum of daily log returns
    # Using direct calculation for clarity and avoiding edge effects
    df['ret_1d'] = np.log(df['close'].shift(-1) / df['close'])
    df['ret_7d'] = np.log(df['close'].shift(-7) / df['close'])
    df['ret_14d'] = np.log(df['close'].shift(-14) / df['close'])
    df['ret_30d'] = np.log(df['close'].shift(-30) / df['close'])
    
    return df


def add_market_features(df_stock: pd.DataFrame, market_data_dict: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    """
    Add market regime features by merging SPX and VIX data.
    
    Features added:
    - SPX_return, SPX_volatility, VIX_level
    - correlation_SPX, beta_SPX
    - relative_strength (alpha vs SPX)
    
    Args:
        df_stock: Stock DataFrame with date and log_return columns
        market_data_dict: Dictionary with '^GSPC' and '^VIX' processed DataFrames
        
    Returns:
        DataFrame with market features merged on date
    """
    df = df_stock.copy()
    df['date_only'] = df['date'].dt.normalize()
    
    # Extract SPX data
    if '^GSPC' in market_data_dict:
        df_spx = market_data_dict['^GSPC'][['date', 'log_return', 'volatility_30d', 'cumulative_return_30d']].copy()
        df_spx['date_only'] = df_spx['date'].dt.normalize()
        df_spx = df_spx[['date_only', 'log_return', 'volatility_30d', 'cumulative_return_30d']].copy()
        df_spx.columns = ['date_only', 'SPX_return', 'SPX_volatility', 'SPX_cumulative_return_30d']
        
        # Use inner join to ensure SPX data exists for all dates (prevents look-ahead bias)
        # This will drop rows where SPX data is missing (market holidays, etc.)
        df = df.merge(df_spx, on='date_only', how='inner')
        
        # Compute correlation and beta with SPX
        df['correlation_SPX'] = df['log_return'].rolling(window=30).corr(df['SPX_return'])
        cov_stock_spx = df['log_return'].rolling(window=30).cov(df['SPX_return'])
        
        # Prevent division by zero in beta calculation
        var_spx = df['SPX_return'].rolling(window=30).var().clip(lower=1e-8)
        df['beta_SPX'] = cov_stock_spx / var_spx
        
        # Relative strength (alpha vs market) - key predictive signal
        df['relative_strength'] = df['cumulative_return_30d'] - df['SPX_cumulative_return_30d']
        
        # Drop temporary SPX cumulative return column
        df.drop(columns=['SPX_cumulative_return_30d'], inplace=True)
    else:
        df['SPX_return'] = np.nan
        df['SPX_volatility'] = np.nan
        df['correlation_SPX'] = np.nan
        df['beta_SPX'] = np.nan
        df['relative_strength'] = np.nan
    
    # Extract VIX data
    if '^VIX' in market_data_dict:
        df_vix = market_data_dict['^VIX'][['date', 'close']].copy()
        df_vix['date_only'] = df_vix['date'].dt.normalize()
        df_vix = df_vix[['date_only', 'close']].copy()
        df_vix.columns = ['date_only', 'VIX_level']
        
        # Use inner join to ensure VIX data exists for all dates
        df = df.merge(df_vix, on='date_only', how='inner')
    else:
        df['VIX_level'] = np.nan
    
    df.drop(columns=['date_only'], inplace=True)
    return df


def process_ticker(df_ticker: pd.DataFrame, market_data_dict: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    """
    Process a single ticker's data through the feature engineering pipeline.
    
    Args:
        df_ticker: Raw OHLCV data for one ticker, sorted by date
        market_data_dict: Dictionary of processed market indices
        
    Returns:
        Processed DataFrame with features and targets
    """
    df_ticker = compute_technical_indicators(df_ticker)
    df_ticker = add_market_features(df_ticker, market_data_dict)
    
    # Handle inf and NaN values
    df_ticker = df_ticker.replace([np.inf, -np.inf], np.nan)
    
    # Only drop rows where FEATURE columns have NaN (not target columns)
    # Target columns (ret_1d, ret_7d, ret_14d, ret_30d) will have NaN at the end due to future returns
    target_cols = ['ret_1d', 'ret_7d', 'ret_14d', 'ret_30d']
    feature_cols = [col for col in df_ticker.columns if col not in target_cols]
    
    # Drop rows where any feature column has NaN
    df_ticker = df_ticker.dropna(subset=feature_cols)
    
    return df_ticker


def normalize_features(
    df: pd.DataFrame,
    split_date: pd.Timestamp,
    feature_cols: List[str]
) -> Tuple[pd.DataFrame, Dict[str, StandardScaler]]:
    """
    Normalize features per-ticker with data leakage prevention.
    
    Critical: Fits scaler ONLY on training data (before split_date),
    then transforms both train and test using training statistics.
    
    Args:
        df: Processed DataFrame with all tickers
        split_date: Date to split train/test (timezone-aware)
        feature_cols: List of feature column names to normalize
        
    Returns:
        Tuple of (normalized DataFrame, dict of fitted scalers per ticker)
    """
    df_normalized = df.copy()
    ticker_scalers = {}
    tickers = sorted(df['ticker'].unique())
    
    for ticker in tickers:
        train_mask = (df_normalized['ticker'] == ticker) & (df_normalized['date'] < split_date)
        test_mask = (df_normalized['ticker'] == ticker) & (df_normalized['date'] >= split_date)
        
        # Fit scaler ONLY on training data
        scaler = StandardScaler()
        df_normalized.loc[train_mask, feature_cols] = scaler.fit_transform(
            df_normalized.loc[train_mask, feature_cols]
        )
        
        # Transform test data using training statistics
        if test_mask.sum() > 0:
            df_normalized.loc[test_mask, feature_cols] = scaler.transform(
                df_normalized.loc[test_mask, feature_cols]
            )
        
        ticker_scalers[ticker] = scaler
    
    return df_normalized, ticker_scalers


def engineer_features(
    df_raw: pd.DataFrame,
    split_date: str = '2024-09-01',
    exclude_cols: List[str] = None
) -> Tuple[pd.DataFrame, Dict[str, StandardScaler], List[str]]:
    """
    Main feature engineering pipeline.
    
    Processes raw OHLCV data into normalized features with technical indicators,
    market regime features, and future return targets. Implements data leakage
    prevention by fitting scalers only on training data.
    
    Args:
        df_raw: Raw DataFrame with columns: ['date', 'ticker', 'open', 'high', 
                'low', 'close', 'volume'] and optionally ['id', 'dividends', 
                'stock_splits']
        split_date: Date string (YYYY-MM-DD) to split train/test, default '2024-09-01'
        exclude_cols: Additional columns to exclude from normalization (optional)
        
    Returns:
        Tuple of:
        - df_processed: Normalized DataFrame with features and targets
        - ticker_scalers: Dict mapping ticker -> fitted StandardScaler
        - feature_cols: List of feature column names used for normalization
        
    Example:
        >>> df_processed, scalers, features = engineer_features(df_raw)
        >>> # Use df_processed for model training
        >>> # Use scalers to transform new data: scalers['AAPL'].transform(new_data)
    """
    # Prepare raw data
    df = df_raw.copy()
    
    # Drop unnecessary columns
    cols_to_drop = ['id', 'dividends', 'stock_splits']
    df.drop(columns=[col for col in cols_to_drop if col in df.columns], inplace=True, errors='ignore')
    
    # Rename timestamp column if needed
    if 'ts' in df.columns:
        df.rename(columns={'ts': 'date'}, inplace=True)
    
    # Ensure date is datetime
    if not pd.api.types.is_datetime64_any_dtype(df['date']):
        df['date'] = pd.to_datetime(df['date'])
    
    # Make split_date timezone-aware to match data
    split_date_ts = pd.Timestamp(split_date, tz='UTC')
    
    # Separate stocks from market indices
    stock_tickers = [t for t in df['ticker'].unique() if not t.startswith('^')]
    market_indices = [t for t in df['ticker'].unique() if t.startswith('^')]
    
    # Process market indices first
    market_data_dict = {}
    for ticker in market_indices:
        df_market = df[df['ticker'] == ticker].copy()
        df_market = df_market.sort_values('date').reset_index(drop=True)
        df_market = compute_technical_indicators(df_market)
        market_data_dict[ticker] = df_market
    
    # Process stock tickers
    processed_dfs = []
    for ticker in stock_tickers:
        df_ticker = df[df['ticker'] == ticker].copy()
        df_ticker = df_ticker.sort_values('date').reset_index(drop=True)
        df_ticker = process_ticker(df_ticker, market_data_dict)
        processed_dfs.append(df_ticker)
    
    # Combine all stock tickers
    df_processed = pd.concat(processed_dfs, ignore_index=True)
    
    # Define feature columns to normalize
    default_exclude = ['date', 'ticker', 'ret_1d', 'ret_7d', 'ret_14d', 'ret_30d']
    if exclude_cols:
        default_exclude.extend(exclude_cols)
    feature_cols = [col for col in df_processed.columns if col not in default_exclude]
    
    # Normalize features with data leakage prevention
    df_normalized, ticker_scalers = normalize_features(
        df_processed, 
        split_date_ts, 
        feature_cols
    )
    
    return df_normalized, ticker_scalers, feature_cols


def get_train_test_split(
    df: pd.DataFrame,
    split_date: str = '2024-09-01'
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Split DataFrame into train and test sets by date.
    
    Args:
        df: Processed DataFrame with 'date' column
        split_date: Date string (YYYY-MM-DD) to split train/test
        
    Returns:
        Tuple of (train_df, test_df)
    """
    split_date_ts = pd.Timestamp(split_date, tz='UTC')
    train_df = df[df['date'] < split_date_ts].copy()
    test_df = df[df['date'] >= split_date_ts].copy()
    return train_df, test_df

async def feature_upload():
    """
    Load OHLCV data from database, engineer features, and upload to Azure.
    
    This function:
    1. Loads raw OHLCV data from PostgreSQL using asyncpg
    2. Runs feature engineering pipeline
    3. Uploads processed data and config to Azure Blob Storage
    """
    try:
        # Load raw data from database using asyncpg
        database_url = os.getenv("DATABASE_URL")
        conn = await asyncpg.connect(database_url)
        
        try:
            # Fetch data as records
            logger.info("Fetching OHLCV data from database...")
            rows = await conn.fetch("SELECT * FROM ohlcv")
            logger.info(f"Fetched {len(rows)} rows from database")
            
            # Convert to pandas DataFrame
            df_raw = pd.DataFrame([dict(row) for row in rows])
            
            # Log column types before conversion
            logger.info(f"Raw data columns: {df_raw.columns.tolist()}")
            logger.info(f"Raw data dtypes: {df_raw.dtypes.to_dict()}")
            
            # Ensure numeric columns are properly typed
            numeric_cols = ['open', 'high', 'low', 'close', 'volume']
            for col in numeric_cols:
                if col in df_raw.columns:
                    df_raw[col] = pd.to_numeric(df_raw[col], errors='coerce')
            
            # Ensure date is datetime
            if 'date' in df_raw.columns:
                df_raw['date'] = pd.to_datetime(df_raw['date'])
            elif 'ts' in df_raw.columns:
                df_raw['ts'] = pd.to_datetime(df_raw['ts'])
            
            logger.info(f"Converted dtypes: {df_raw.dtypes.to_dict()}")
            
            # Run feature engineering
            logger.info("Starting feature engineering...")
            df_processed, ticker_scalers, feature_cols = engineer_features(df_raw)
            
            # Split into train and test
            df_train, df_test = get_train_test_split(df_processed)
            
            logger.info(f"Processed shape: {df_processed.shape}")
            logger.info(f"Features: {len(feature_cols)}")
            logger.info(f"Train samples: {len(df_train)}")
            logger.info(f"Test samples: {len(df_test)}")
            logger.info(f"Tickers: {sorted(df_processed['ticker'].unique())}")
            
            # Upload to Azure
            target_cols = ['ret_1d', 'ret_7d', 'ret_14d', 'ret_30d']
            tickers = sorted([t for t in df_processed['ticker'].unique() if t not in ['^GSPC', '^VIX']])
            
            connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
            blob_service_client = BlobServiceClient.from_connection_string(connection_string)
            
            # Upload processed_data.parquet to datasets container
            logger.info("Uploading to Azure...")
            container_client = blob_service_client.get_container_client("datasets")
            parquet_buffer = io.BytesIO()
            df_processed.to_parquet(parquet_buffer, index=False)
            parquet_buffer.seek(0)
            container_client.upload_blob(name="processed_data.parquet", data=parquet_buffer, overwrite=True)
            logger.info("✓ Uploaded processed_data.parquet to datasets container")
            
            # Upload config.json to models container
            config = {
                'feature_cols': feature_cols,
                'target_cols': target_cols,
                'tickers': tickers
            }
            container_client = blob_service_client.get_container_client("models")
            config_json = json.dumps(config, indent=2)
            container_client.upload_blob(name="config.json", data=config_json, overwrite=True)
            logger.info("✓ Uploaded config.json to models container")
            
        finally:
            # Always close the connection
            await conn.close()
            
    except Exception as e:
        logger.error(f"Error in feature_upload: {str(e)}", exc_info=True)
        raise


if __name__ == "__main__":
    asyncio.run(feature_upload())
    

