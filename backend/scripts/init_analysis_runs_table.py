"""
Initialize analysis_runs table in PostgreSQL database

Run this script to create the table for storing analysis run history.
"""

import asyncio
import sys
import os
import logging

# Add backend directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db.connection import get_pg_pool, init_db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def init_table():
    """Create the analysis_runs table"""
    
    # Read schema file
    schema_path = os.path.join(os.path.dirname(__file__), '..', 'db', 'analysis_runs_schema.sql')
    
    try:
        with open(schema_path, 'r') as f:
            schema_sql = f.read()
        
        logger.info("✅ Read schema file successfully")
        
    except Exception as e:
        logger.error(f"❌ Error reading schema file: {e}")
        return False
    
    # Execute schema
    try:
        pool = get_pg_pool()
        if not pool:
            logger.error("❌ PostgreSQL connection pool not available")
            return False
        
        async with pool.acquire() as conn:
            # Execute the schema SQL
            await conn.execute(schema_sql)
            logger.info("✅ Successfully created analysis_runs table")
            
            # Check if table exists and get count
            count = await conn.fetchval("SELECT COUNT(*) FROM analysis_runs")
            logger.info(f"✅ Table initialized with {count} existing runs")
            
            return True
            
    except Exception as e:
        logger.error(f"❌ Error creating table: {e}", exc_info=True)
        return False


async def main():
    """Main execution"""
    logger.info("=" * 60)
    logger.info("Initializing analysis_runs table on Azure PostgreSQL")
    logger.info("=" * 60)
    
    # Initialize connection pool first
    logger.info("🔌 Connecting to Azure PostgreSQL...")
    await init_db()
    logger.info("✅ Connection established")
    
    success = await init_table()
    
    if success:
        logger.info("\n" + "=" * 60)
        logger.info("✅ SUCCESS: analysis_runs table created on Azure PostgreSQL!")
        logger.info("=" * 60)
        logger.info("Location: comp4805-sql.postgres.database.azure.com")
        logger.info("Database: project_dev")
        logger.info("Table: analysis_runs")
        logger.info("\nRun history will now be stored in PostgreSQL instead of JSONL files.")
    else:
        logger.error("\n" + "=" * 60)
        logger.error("❌ FAILED: Could not initialize table")
        logger.error("=" * 60)
        logger.error("Check the error messages above.")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())

