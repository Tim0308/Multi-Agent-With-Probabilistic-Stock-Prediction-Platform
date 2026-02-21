import asyncpg
import motor.motor_asyncio
import redis.asyncio as aioredis
import os
import sys
import config
import asyncio
from typing import Optional

# Add parent directory to path for LSTM inference import
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from utils.agent_utils.lstm_inference import LSTMPredictor

POSTGRES_URL = os.getenv("DATABASE_URL")
MONGO_URL = os.getenv("MONGODB_URL")
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379")

pg_pool: asyncpg.pool.Pool | None = None
mongo_client = None
redis_client = None

# Global LSTM predictor instance - singleton
_lstm_predictor = None
_lstm_lock = asyncio.Lock()

async def init_db():
    global pg_pool, mongo_client, redis_client
    print("Initializing database connections...")
    
    pg_pool = await asyncpg.create_pool(dsn=POSTGRES_URL)
    mongo_client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URL)
    redis_client = aioredis.from_url(REDIS_URL)
    print("Connection pools created")

    # Initialize PostgreSQL schema
    try:
        async with pg_pool.acquire() as conn:
            # Get the absolute path to the schema file
            import os
            current_dir = os.path.dirname(os.path.abspath(__file__))
            
            # Execute datafeed schema
            schema_path = os.path.join(current_dir, "datafeed_schema.sql")
            
            print(f"Looking for schema file at: {schema_path}")
            print(f"Current working directory: {os.getcwd()}")
            print(f"File exists: {os.path.exists(schema_path)}")
            
            with open(schema_path, "r") as f:
                schema_sql = f.read()
            
            print(f"Schema SQL length: {len(schema_sql)} characters")
            print(f"Schema preview: {schema_sql[:100]}...")
            
            await conn.execute(schema_sql)
            print("PostgreSQL datafeed schema executed successfully!")
            
            # Execute backtest schema
            backtest_schema_path = os.path.join(current_dir, "backtest_schema.sql")
            
            if os.path.exists(backtest_schema_path):
                with open(backtest_schema_path, "r") as f:
                    backtest_sql = f.read()
                
                await conn.execute(backtest_sql)
                print("PostgreSQL backtest schema executed successfully!")
            else:
                print(f"Backtest schema not found at: {backtest_schema_path}")
            
    except Exception as e:
        print(f"Error executing PostgreSQL schema: {e}")
        raise

    # Initialize MongoDB collections
    try:
        db = mongo_client.get_default_database()
        # Create collections: earnings, income_stmt, earnings_call
        collections_to_create = config.mongo_collections
        
        for collection_name in collections_to_create:
            # Create collection if it doesn't exist
            await db.create_collection(collection_name)
            print(f"MongoDB collection '{collection_name}' created/verified")
            
        print("MongoDB collections initialized successfully!")
        
    except Exception as e:
        print(f"Error initializing MongoDB collections: {e}")

  


async def close_db():
    global pg_pool, mongo_client, redis_client
    
    if pg_pool:
        await pg_pool.close()
    if mongo_client:
        mongo_client.close()
    if redis_client:
        await redis_client.close()

# create getters for connection pools
def get_pg_pool():
    return pg_pool

def get_mongo_client():
    return mongo_client

def get_mongo_db():
    if mongo_client:
        # Since MONGO_URL includes /project_dev, get_default_database() returns project_dev
        return mongo_client.get_default_database()
    return None

def get_redis_client():
    return redis_client

async def get_lstm_predictor():
    """
    Get singleton LSTM predictor instance.
    Loads the model only once on first call, then reuses it for all subsequent calls.
    Thread-safe using asyncio.Lock.
    
    Returns:
        LSTMPredictor instance ready to make predictions
    """
    global _lstm_predictor
    
    if _lstm_predictor is None:
        async with _lstm_lock:
            # Double-check after acquiring lock
            if _lstm_predictor is None:
                print("Loading LSTM predictor (first time only)...")
                
                # Run blocking initialization in thread pool to avoid blocking event loop
                loop = asyncio.get_event_loop()
                _lstm_predictor = await loop.run_in_executor(None, LSTMPredictor)
                print("LSTM predictor loaded and cached!")
    
    return _lstm_predictor
