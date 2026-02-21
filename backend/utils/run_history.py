"""
Run History Storage Module - PostgreSQL Version

Stores analysis results in PostgreSQL database for better querying and scalability.
"""

import json
import logging
from datetime import datetime
from typing import List, Dict, Optional
import uuid

logger = logging.getLogger(__name__)

# Import database connection
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from db.connection import get_pg_pool


async def save_run(analysis_result: dict) -> str:
    """
    Save an analysis run to PostgreSQL database.
    
    Args:
        analysis_result: Complete analysis response dictionary
        
    Returns:
        run_id: Unique identifier for this run
    """
    try:
        # Get database pool
        pool = get_pg_pool()
        if not pool:
            logger.error("PostgreSQL pool not available, cannot save run")
            return str(uuid.uuid4())
        
        # Generate unique run ID
        run_id = str(uuid.uuid4())
        
        # Extract timestamp or use current time
        timestamp = analysis_result.get("timestamp")
        if timestamp:
            try:
                timestamp_dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            except:
                timestamp_dt = datetime.utcnow()
        else:
            timestamp_dt = datetime.utcnow()
        
        # Extract denormalized fields for fast querying
        orchestrator_output = analysis_result.get("orchestrator_output", {})
        final_decision = analysis_result.get("final_decision", {})
        
        ticker = orchestrator_output.get("ticker", "UNKNOWN")
        time_horizon = orchestrator_output.get("time_period", "14d")
        analysis_date_str = orchestrator_output.get("date_of_request", datetime.utcnow().date().isoformat())
        
        # Parse analysis_date
        try:
            analysis_date = datetime.fromisoformat(analysis_date_str).date()
        except:
            analysis_date = datetime.utcnow().date()
        
        decision = final_decision.get("decision", "HOLD").upper()
        weighted_probability = final_decision.get("weighted_probability", 0.5)
        confidence = final_decision.get("confidence", 0.5)
        
        user_query = analysis_result.get("user_query", "")
        status = analysis_result.get("status", "success")
        error = analysis_result.get("error")
        
        # Insert into database
        async with pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO analysis_runs (
                    run_id, timestamp, user_query,
                    ticker, analysis_date, time_horizon,
                    decision, weighted_probability, confidence,
                    orchestrator_output, ml_baseline,
                    fundamental_output, sentiment_output,
                    final_decision, timings,
                    status, error
                ) VALUES (
                    $1, $2, $3, $4, $5, $6, $7, $8, $9,
                    $10, $11, $12, $13, $14, $15, $16, $17
                )
            """,
                run_id,
                timestamp_dt,
                user_query,
                ticker,
                analysis_date,
                time_horizon,
                decision,
                float(weighted_probability),
                float(confidence),
                json.dumps(orchestrator_output),
                json.dumps(analysis_result.get("ml_baseline", {})),
                json.dumps(analysis_result.get("fundamental_output", {})),
                json.dumps(analysis_result.get("sentiment_output", {})),
                json.dumps(final_decision),
                json.dumps(analysis_result.get("timings", {})),
                status,
                error
            )
        
        logger.info(f"Saved run {run_id} to PostgreSQL database")
        return run_id
        
    except Exception as e:
        logger.error(f"Error saving run to database: {e}", exc_info=True)
        # Return a temp ID even if save fails (don't break the API)
        return str(uuid.uuid4())


async def get_run(run_id: str) -> Optional[dict]:
    """
    Get a specific run by ID from PostgreSQL.
    
    Args:
        run_id: The unique identifier of the run
        
    Returns:
        Run data dictionary or None if not found
    """
    try:
        pool = get_pg_pool()
        if not pool:
            logger.error("PostgreSQL pool not available")
            return None
        
        async with pool.acquire() as conn:
            row = await conn.fetchrow("""
                SELECT 
                    run_id, timestamp, user_query,
                    ticker, analysis_date, time_horizon,
                    decision, weighted_probability, confidence,
                    orchestrator_output, ml_baseline,
                    fundamental_output, sentiment_output,
                    final_decision, timings,
                    status, error
                FROM analysis_runs
                WHERE run_id = $1
            """, run_id)
            
            if not row:
                return None
            
            # Handle timestamp conversion
            ts = row["timestamp"]
            if ts:
                timestamp_str = ts.replace(tzinfo=None).isoformat() + "Z"
            else:
                timestamp_str = datetime.utcnow().isoformat() + "Z"
            
            # Parse JSONB fields (asyncpg returns them as strings, not dicts)
            def parse_jsonb(value):
                if value is None:
                    return {}
                if isinstance(value, str):
                    try:
                        return json.loads(value)
                    except:
                        return {}
                return value  # Already a dict
            
            # Convert to dictionary matching JSONL format
            return {
                "run_id": str(row["run_id"]),
                "timestamp": timestamp_str,
                "user_query": row["user_query"],
                "orchestrator_output": parse_jsonb(row["orchestrator_output"]),
                "ml_baseline": parse_jsonb(row["ml_baseline"]),
                "fundamental_output": parse_jsonb(row["fundamental_output"]),
                "sentiment_output": parse_jsonb(row["sentiment_output"]),
                "final_decision": parse_jsonb(row["final_decision"]),
                "timings": parse_jsonb(row["timings"]),
                "status": row["status"],
                "error": row["error"]
            }
        
    except Exception as e:
        logger.error(f"Error getting run {run_id}: {e}", exc_info=True)
        return None


async def list_runs(
    ticker: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    decision: Optional[str] = None,
    limit: int = 50,
    offset: int = 0
) -> List[dict]:
    """
    List runs with optional filters from PostgreSQL.
    
    Args:
        ticker: Filter by ticker symbol
        start_date: Filter runs after this date (ISO format)
        end_date: Filter runs before this date (ISO format)
        decision: Filter by decision type ('BUY', 'SELL', 'HOLD')
        limit: Maximum number of runs to return
        offset: Number of runs to skip (for pagination)
        
    Returns:
        List of run dictionaries, newest first
    """
    try:
        pool = get_pg_pool()
        if not pool:
            logger.error("PostgreSQL pool not available")
            return []
        
        # Build dynamic query
        conditions = []
        params = []
        param_count = 1
        
        if ticker:
            conditions.append(f"ticker = ${param_count}")
            params.append(ticker.upper())
            param_count += 1
        
        if start_date:
            conditions.append(f"timestamp >= ${param_count}")
            params.append(start_date)
            param_count += 1
        
        if end_date:
            conditions.append(f"timestamp <= ${param_count}")
            params.append(end_date)
            param_count += 1
        
        if decision:
            conditions.append(f"decision = ${param_count}")
            params.append(decision.upper())
            param_count += 1
        
        where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
        
        query = f"""
            SELECT 
                run_id, timestamp, user_query,
                ticker, analysis_date, time_horizon,
                decision, weighted_probability, confidence,
                orchestrator_output, ml_baseline,
                fundamental_output, sentiment_output,
                final_decision, timings,
                status, error
            FROM analysis_runs
            {where_clause}
            ORDER BY timestamp DESC
            LIMIT ${param_count} OFFSET ${param_count + 1}
        """
        
        params.extend([limit, offset])
        
        async with pool.acquire() as conn:
            rows = await conn.fetch(query, *params)
            
            # Convert to list of dictionaries
            runs = []
            for row in rows:
                # Handle timestamp conversion - ensure ISO format with Z suffix
                ts = row["timestamp"]
                if ts:
                    # Remove timezone info and add Z (UTC marker)
                    timestamp_str = ts.replace(tzinfo=None).isoformat() + "Z"
                else:
                    timestamp_str = datetime.utcnow().isoformat() + "Z"
                
                # Parse JSONB fields (asyncpg returns them as strings, not dicts)
                def parse_jsonb(value):
                    if value is None:
                        return {}
                    if isinstance(value, str):
                        try:
                            return json.loads(value)
                        except:
                            return {}
                    return value  # Already a dict
                
                runs.append({
                    "run_id": str(row["run_id"]),
                    "timestamp": timestamp_str,
                    "user_query": row["user_query"],
                    "orchestrator_output": parse_jsonb(row["orchestrator_output"]),
                    "ml_baseline": parse_jsonb(row["ml_baseline"]),
                    "fundamental_output": parse_jsonb(row["fundamental_output"]),
                    "sentiment_output": parse_jsonb(row["sentiment_output"]),
                    "final_decision": parse_jsonb(row["final_decision"]),
                    "timings": parse_jsonb(row["timings"]),
                    "status": row["status"],
                    "error": row["error"]
                })
            
            logger.info(f"Listed {len(runs)} runs from database (filters: ticker={ticker}, decision={decision})")
            return runs
        
    except Exception as e:
        logger.error(f"Error listing runs: {e}", exc_info=True)
        return []


async def get_runs_count(ticker: Optional[str] = None) -> int:
    """
    Get total number of runs, optionally filtered by ticker.
    
    Args:
        ticker: Optional ticker filter
        
    Returns:
        Number of runs
    """
    try:
        pool = get_pg_pool()
        if not pool:
            return 0
        
        if ticker:
            query = "SELECT COUNT(*) FROM analysis_runs WHERE ticker = $1"
            params = [ticker.upper()]
        else:
            query = "SELECT COUNT(*) FROM analysis_runs"
            params = []
        
        async with pool.acquire() as conn:
            count = await conn.fetchval(query, *params)
            return count or 0
        
    except Exception as e:
        logger.error(f"Error counting runs: {e}", exc_info=True)
        return 0


async def delete_run(run_id: str) -> bool:
    """
    Delete a specific run by ID from PostgreSQL.
    
    Args:
        run_id: The unique identifier of the run to delete
        
    Returns:
        True if deleted, False if not found or error
    """
    try:
        pool = get_pg_pool()
        if not pool:
            return False
        
        async with pool.acquire() as conn:
            result = await conn.execute("""
                DELETE FROM analysis_runs
                WHERE run_id = $1
            """, run_id)
            
            # Check if any row was deleted
            if result == "DELETE 0":
                return False
            
            logger.info(f"Successfully deleted run {run_id}")
            return True
        
    except Exception as e:
        logger.error(f"Error deleting run {run_id}: {e}", exc_info=True)
        return False


async def get_summary_stats() -> dict:
    """
    Get summary statistics about runs from PostgreSQL.
    
    Returns:
        Dictionary with stats (total_runs, by_decision, by_ticker, etc.)
    """
    try:
        pool = get_pg_pool()
        if not pool:
            return {
                "total_runs": 0,
                "by_decision": {},
                "by_ticker": {},
                "top_tickers": [],
                "recent_runs": []
            }
        
        async with pool.acquire() as conn:
            # Total runs
            total = await conn.fetchval("SELECT COUNT(*) FROM analysis_runs") or 0
            
            # By decision
            by_decision_rows = await conn.fetch("""
                SELECT decision, COUNT(*) as count
                FROM analysis_runs
                GROUP BY decision
            """)
            by_decision = {row["decision"]: row["count"] for row in by_decision_rows}
            
            # By ticker
            by_ticker_rows = await conn.fetch("""
                SELECT ticker, COUNT(*) as count
                FROM analysis_runs
                GROUP BY ticker
            """)
            by_ticker = {row["ticker"]: row["count"] for row in by_ticker_rows}
            
            # Top tickers
            top_tickers_rows = await conn.fetch("""
                SELECT ticker, COUNT(*) as count
                FROM analysis_runs
                GROUP BY ticker
                ORDER BY count DESC
                LIMIT 5
            """)
            top_tickers = [{"ticker": row["ticker"], "count": row["count"]} for row in top_tickers_rows]
            
            # Recent runs
            recent_rows = await conn.fetch("""
                SELECT ticker, timestamp, decision
                FROM analysis_runs
                ORDER BY timestamp DESC
                LIMIT 10
            """)
            recent_runs = [{
                "ticker": row["ticker"],
                "timestamp": row["timestamp"].isoformat() + "Z",
                "decision": row["decision"]
            } for row in recent_rows]
            
            return {
                "total_runs": total,
                "by_decision": by_decision,
                "by_ticker": by_ticker,
                "top_tickers": top_tickers,
                "recent_runs": recent_runs
            }
        
    except Exception as e:
        logger.error(f"Error getting summary stats: {e}", exc_info=True)
        return {
            "total_runs": 0,
            "by_decision": {},
            "by_ticker": {},
            "top_tickers": [],
            "recent_runs": []
        }


# Compatibility function for initialization (no-op for PostgreSQL)
def init_run_history():
    """
    Initialize run history storage.
    For PostgreSQL, this is a no-op (table should exist from schema).
    """
    logger.info("Using PostgreSQL for run history storage")
    return True
