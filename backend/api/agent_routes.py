from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, timedelta
import config
import asyncio
import logging
import sys
import os
import time
import numpy as np

# Add utils directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from utils.agent_utils.agent_call import run_analysis_pipeline
from utils.run_history import save_run, get_run, list_runs, get_runs_count, delete_run, get_summary_stats
from db.connection import get_pg_pool
from agents.fundamental_agent import create_fundamental_agent, AgentContext as FundamentalContext
from agents.sentiment_agent import create_sentiment_agent, AgentContext as SentimentContext
from agents.orchestrator import create_orchestrator_agent

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/agents",
    tags=["agents"]
)


# ============================================================================
# Request/Response Models
# ============================================================================

class AnalysisRequest(BaseModel):
    """Request model for stock analysis"""
    query: str = Field(
        ...,
        description="User query for stock analysis",
        examples=["Analyze the probability of Apple going up in the next 14 days"]
    )
    model_name: Optional[str] = Field(
        default="gemini-2.5-flash",
        description="Gemini model to use for analysis"
    )


class AnalysisResponse(BaseModel):
    """Response model for stock analysis"""
    user_query: str
    status: str
    run_id: Optional[str] = None
    orchestrator_output: Optional[dict] = None
    ml_baseline: Optional[dict] = None
    fundamental_output: Optional[dict] = None
    sentiment_output: Optional[dict] = None
    final_decision: Optional[dict] = None
    timings: Optional[dict] = None
    error: Optional[str] = None




class BatchAnalysisResponse(BaseModel):
    """Response model for batch stock analysis"""
    total_queries: int
    successful: int
    failed: int
    total_time_seconds: float
    average_time_seconds: float
    results: List[AnalysisResponse]


class IndividualAgentRequest(BaseModel):
    """Request model for individual agent testing"""
    queries: List[str] = Field(
        ..., 
        description="List containing the user query (single element)",
        examples=[["Today is 2025-01-10, Analyze the probability of NVDA going up in the next 14 days"]]
    )
    model_name: Optional[str] = Field(
        default="gemini-2.5-flash-lite-preview-09-2025",
        description="Gemini model to use for analysis"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "queries": ["Today is 2025-01-10, Analyze the probability of NVDA going up in the next 14 days"],
                "model_name": "gemini-2.5-flash-lite-preview-09-2025"
            }
        }


class IndividualAgentResponse(BaseModel):
    """Response model for individual agent"""
    ticker: str
    analysis: str
    output: List[dict]
    sources_used: Optional[dict] = None
    sources_breakdown: Optional[dict] = None
    fetched_data_keys: List[str]
    execution_time: float
    error: Optional[str] = None


# ============================================================================
# API Endpoints
# ============================================================================

@router.post("/analyze", response_model=AnalysisResponse)
async def analyze_stock(request: AnalysisRequest):
    """
    Run complete stock analysis pipeline.
    
    This endpoint orchestrates the entire analysis workflow:
    1. Orchestrator agent refines query and generates ML baseline
    2. Fundamental agent analyzes fundamental data (FRED, news, earnings, financials)
    3. Sentiment agent analyzes sentiment data (tweets, reddit posts)
    4. CIO agent aggregates results and makes final decision
    
    Args:
        request: AnalysisRequest with user query and optional model name
    
    Returns:
        AnalysisResponse with complete pipeline results including final decision
    
    Example:
        ```json
        {
            "query": "Analyze the probability of Apple going up in the next 14 days",
            "model_name": "gemini-2.5-flash"
        }
        ```
    """
    
    try:
        logger.info(f"Received analysis request: {request.query}")
        
        # Get model name with default
        model_name = request.model_name or "gemini-2.5-flash-lite-preview-09-2025"
        
        # Run the complete pipeline
        result = await run_analysis_pipeline(
            user_query=request.query,
            model_name=model_name
        )
        
        # Check if pipeline succeeded
        if result.get("status") == "error":
            logger.error(f"Pipeline failed: {result.get('error')}")
            raise HTTPException(
                status_code=500,
                detail=f"Analysis pipeline failed: {result.get('error')}"
            )
        
        logger.info("Analysis pipeline completed successfully")
        
        # Save run to history (now async)
        run_id = await save_run(result)
        result["run_id"] = run_id
        logger.info(f"Saved analysis run with ID: {run_id}")
        
        return AnalysisResponse(**result)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in analyze endpoint: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@router.post("/analyze-batch/", response_model=BatchAnalysisResponse)
async def analyze_batch():
    """
    Run multiple stock analysis pipelines concurrently.
    
    This endpoint processes multiple queries in parallel, significantly faster
    than calling the single /analyze endpoint multiple times.
    
    Returns:
        BatchAnalysisResponse with all results and performance metrics

    """
    # 10 queries is max
    try:
        queries = [
            "Today is 2025-03-11, Analyze the probability of Apple going up in the next 14 days",
            "Today is 2025-03-11, Analyze the probability of Tesla going up in the next 14 days",
            "Today is 2025-03-11, Analyze the probability of NVDA going up in the next 14 days",
            "Today is 2025-03-11, Analyze the probability of META going up in the next 14 days",
            "Today is 2025-03-11, Analyze the probability of AMZN going up in the next 14 days",
            # "Today is 2025-03-11, Analyze the probability of TSM going up in the next 14 days",
            # "Today is 2025-03-11, Analyze the probability of PLTR going up in the next 14 days",
            # "Today is 2025-03-11, Analyze the probability of IBM going up in the next 14 days",
            # "Today is 2025-03-11, Analyze the probability of MSTR going up in the next 14 days",
            # "Today is 2025-03-11, Analyze the probability of CVNA going up in the next 14 days",
        ]
        
        logger.info(f"Starting batch analysis with {len(queries)} queries")
        
        # Record start time
        start_time = time.time()
        
        # Run all pipelines concurrently with timeout
        # Set timeout to 10 minutes (600 seconds) for all queries
        logger.info("Launching concurrent pipeline executions...")
        try:
            results = await asyncio.wait_for(
                asyncio.gather(
                    *[run_analysis_pipeline(query) for query in queries],
                    return_exceptions=True
                ),
                timeout=1200.0
            )
            logger.info("All pipeline executions completed")
        except asyncio.TimeoutError:
            logger.error("Batch analysis timed out after 600 seconds")
            raise HTTPException(
                status_code=504,
                detail="Batch analysis timed out after 10 minutes"
            )
        
        # Calculate total time
        total_time = time.time() - start_time
        logger.info(f"Batch processing took {total_time:.2f} seconds")
        
        # Process results and handle exceptions
        processed_results = []
        successful = 0
        failed = 0
        
        for i, (query, result) in enumerate(zip(queries, results), 1):
            logger.info(f"Processing result {i}/{len(queries)}")
            
            if isinstance(result, Exception):
                # Exception occurred during pipeline execution
                logger.error(f"Pipeline exception for query '{query}': {str(result)}")
                processed_results.append(AnalysisResponse(
                    user_query=query,
                    status="error",
                    error=f"Pipeline exception: {str(result)}"
                ))
                failed += 1
            elif isinstance(result, dict):
                # Result is a dictionary (normal pipeline result)
                if result.get("status") == "error":
                    # Pipeline returned error status
                    logger.error(f"Pipeline failed for query '{query}': {result.get('error')}")
                    processed_results.append(AnalysisResponse(**result))
                    failed += 1
                else:
                    # Success
                    logger.info(f"Query {i} completed successfully")
                    processed_results.append(AnalysisResponse(**result))
                    successful += 1
            else:
                # Unexpected result type
                logger.error(f"Unexpected result type for query '{query}': {type(result)}")
                processed_results.append(AnalysisResponse(
                    user_query=query,
                    status="error",
                    error=f"Unexpected result type: {type(result)}"
                ))
                failed += 1
        
        logger.info(f"Batch analysis completed: {successful} successful, {failed} failed, {total_time:.2f}s total")
        
        return BatchAnalysisResponse(
            total_queries=len(queries),
            successful=successful,
            failed=failed,
            total_time_seconds=round(total_time, 2),
            average_time_seconds=round(total_time / len(queries), 2),
            results=processed_results
        )
        
    except Exception as e:
        logger.error(f"Error in batch analyze endpoint: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@router.post("/fundamental", response_model=IndividualAgentResponse)
async def run_fundamental_agent(request: IndividualAgentRequest):
    """
    Run fundamental agent independently for testing.
    
    This endpoint first runs the orchestrator to refine the query and generate
    fundamental analysis plans, then executes the fundamental agent with those plans.
    
    Args:
        request: IndividualAgentRequest with queries list and optional model_name
    
    Returns:
        IndividualAgentResponse with analysis results
    
    Example:
        ```json
        {
            "queries": ["Today is 2025-01-10, Analyze the probability of NVDA going up in the next 14 days"]
        }
        ```
    """
    try:
        # Extract user query from list
        if not request.queries or len(request.queries) == 0:
            raise HTTPException(status_code=400, detail="queries list cannot be empty")
        user_query = request.queries[0]
        
        logger.info(f"Running fundamental agent for query: {user_query}")
        start_time = time.time()
        
        # Get model name with default
        model_name = request.model_name or "gemini-2.5-flash-lite-preview-09-2025"
        
        # Step 1: Run orchestrator to get plans and ML context
        
        orchestrator = create_orchestrator_agent(model_name=model_name)
        orchestrator_result = await orchestrator.run(user_query)
        
        if "error" in orchestrator_result:
            logger.error(f"Orchestrator failed: {orchestrator_result['error']}")
            raise HTTPException(
                status_code=500,
                detail=f"Orchestrator failed: {orchestrator_result['error']}"
            )
        
        # Extract fundamental plans and ML context
        fundamental_plans = orchestrator_result.get("fundamental_plans", {}).get("queries", [])
        ml_result = orchestrator_result.get("ml_result")
        ml_context = ml_result.interpretation if ml_result else ""
        ticker = orchestrator_result.get("ticker", "")
        
        logger.info(f"Orchestrator generated {len(fundamental_plans)} fundamental queries for {ticker}")
        
        # Step 2: Run fundamental agent with generated plans
        agent = create_fundamental_agent(model_name=model_name)
        result = await agent.run(
            queries=fundamental_plans,
            # ml_context=ml_context,
            ticker=ticker
        )
        
        execution_time = time.time() - start_time
        logger.info(f"Fundamental agent completed in {execution_time:.2f}s")
        
        # Extract final analysis if available
        final_analysis = result.get("final_analysis", {})
        
        return IndividualAgentResponse(
            ticker=final_analysis.get("ticker", ticker),
            analysis=final_analysis.get("analysis", "No analysis performed"),
            output=final_analysis.get("output", []),
            sources_used=final_analysis.get("sources_used"),
            fetched_data_keys=result.get("fetched_data_keys", []),
            execution_time=round(execution_time, 2)
        )
        
    except Exception as e:
        logger.error(f"Error running fundamental agent: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Fundamental agent failed: {str(e)}"
        )


@router.post("/sentiment", response_model=IndividualAgentResponse)
async def run_sentiment_agent(request: IndividualAgentRequest):
    """
    Run sentiment agent independently for testing.
    
    This endpoint first runs the orchestrator to refine the query and generate
    sentiment analysis plans, then executes the sentiment agent with those plans.
    
    Args:
        request: IndividualAgentRequest with queries list and optional model_name
    
    Returns:
        IndividualAgentResponse with sentiment analysis results
    
    Example:
        ```json
        {
            "queries": ["Today is 2025-01-10, Analyze the probability of NVDA going up in the next 14 days"]
        }
        ```
    """
    try:
        # Extract user query from list
        if not request.queries or len(request.queries) == 0:
            raise HTTPException(status_code=400, detail="queries list cannot be empty")
        user_query = request.queries[0]
        
        logger.info(f"Running sentiment agent for query: {user_query}")
        start_time = time.time()
        
        # Get model name with default
        model_name = request.model_name or "gemini-2.5-flash-lite-preview-09-2025"
        
        # Step 1: Run orchestrator to get plans and ML context
        
        orchestrator = create_orchestrator_agent(model_name=model_name)
        orchestrator_result = await orchestrator.run(user_query)
        
        if "error" in orchestrator_result:
            logger.error(f"Orchestrator failed: {orchestrator_result['error']}")
            raise HTTPException(
                status_code=500,
                detail=f"Orchestrator failed: {orchestrator_result['error']}"
            )
        
        # Extract sentiment plans and ML context
        sentiment_plans = orchestrator_result.get("sentiment_plans", {}).get("queries", [])
        ml_result = orchestrator_result.get("ml_result")
        ml_context = ml_result.interpretation if ml_result else ""
        ticker = orchestrator_result.get("ticker", "")
        
        logger.info(f"Orchestrator generated {len(sentiment_plans)} sentiment queries for {ticker}")
        
        # Step 2: Run sentiment agent with generated plans
        agent = create_sentiment_agent(model_name=model_name)
        result = await agent.run(
            queries=sentiment_plans,
            # ml_context=ml_context,
            ticker=ticker
        )
        
        execution_time = time.time() - start_time
        logger.info(f"Sentiment agent completed in {execution_time:.2f}s")
        
        # Extract final analysis if available
        final_analysis = result.get("final_analysis", {})
        
        return IndividualAgentResponse(
            ticker=final_analysis.get("ticker", ticker),
            analysis=final_analysis.get("analysis", "No analysis performed"),
            output=final_analysis.get("output", []),
            sources_breakdown=final_analysis.get("sources_breakdown"),
            fetched_data_keys=result.get("fetched_data_keys", []),
            execution_time=round(execution_time, 2)
        )
        
    except Exception as e:
        logger.error(f"Error running sentiment agent: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Sentiment agent failed: {str(e)}"
        )


@router.post("/backtest-collect")
async def backtest_collect(
    start_date: str,
    end_date: str, 
    period: int
):
    """
    Collect AI predictions for backtesting over a specified date range.
    
    This endpoint runs the analysis pipeline for each ticker in the universe (mag7 + spec)
    on each date in the backtest period, storing all predictions in the backtest_signals table.
    
    Process:
    1. Get tickers from config.universe (mag7 + spec)
    2. Generate all dates between start_date and end_date
    3. For each date, run pipeline for all tickers in parallel (max 8 concurrent)
    4. Extract final decision (signal, confidence, probability) from each result
    5. Store predictions in backtest_signals table
    
    Args:
        start_date: Start date of backtest period (YYYY-MM-DD)
        end_date: End date of backtest period (YYYY-MM-DD)
        period: Prediction period in days (1, 7, 14, or 30)
    
    Returns:
        Dict with backtest execution statistics
    
    Example:
        POST /agents/backtest-collect?start_date=2025-01-01&end_date=2025-03-31&period=14
    """
    
    try:
        # Parse dates
        start_date_obj = datetime.strptime(start_date, "%Y-%m-%d").date()
        end_date_obj = datetime.strptime(end_date, "%Y-%m-%d").date()
        
        # Get tickers from config.universe (mag7 + spec)
        tickers = config.universe.get("spec", []) + config.universe.get("mag7", [])
        
        # Validate period
        if period not in [1, 7, 14, 30]:
            raise HTTPException(
                status_code=400,
                detail=f"Period must be 1, 7, 14, or 30 days. Got: {period}"
            )
        
        # Get database connection
        pg_pool = get_pg_pool()
        if not pg_pool:
            raise HTTPException(
                status_code=500,
                detail="Database connection not initialized"
            )
        
        # Fetch all unique trading days from ohlcv table for stocks (filter for AAPL to get actual trading days)
        async with pg_pool.acquire() as conn:
            trading_days_result = await conn.fetch("""
                SELECT DISTINCT DATE(ts) as trading_date
                FROM ohlcv
                WHERE ticker = 'AAPL' 
                AND DATE(ts) >= $1 AND DATE(ts) <= $2
                ORDER BY trading_date
            """, start_date_obj, end_date_obj)
        
        if not trading_days_result:
            raise HTTPException(
                status_code=400,
                detail=f"No trading days found for AAPL between {start_date} and {end_date}"
            )
        
        # Extract trading days and select every Nth trading day based on period
        all_trading_days = [row['trading_date'] for row in trading_days_result]
        all_dates = all_trading_days[::period]  # Select every period-th trading day
        # return {"all_dates": all_dates}
        logger.info(f"Starting backtest: {len(all_dates)} dates × {len(tickers)} tickers = {len(all_dates) * len(tickers)} total predictions")
        
        # Initialize counters
        total_start_time = time.time()
        total_predictions = 0
        successful_predictions = 0
        failed_predictions = 0
        signals_saved = 0
        
        # Generate all queries upfront
        all_queries = []
        query_metadata = []  # Store (ticker, date) for each query
        
        for current_date in all_dates:
            for ticker in tickers:
                query = f"Today is {current_date.strftime('%Y-%m-%d')}, Analyze the probability of {ticker} going up in the next {period} days"
                all_queries.append(query)
                query_metadata.append((ticker, current_date))
        
        logger.info(f"Starting backtest: {len(all_queries)} total queries ({len(all_dates)} dates × {len(tickers)} tickers)")
        
        # Process queries in batches of 5
        BATCH_SIZE = 5
        
        for batch_idx in range(0, len(all_queries), BATCH_SIZE):
            batch_queries = all_queries[batch_idx:batch_idx + BATCH_SIZE]
            batch_metadata = query_metadata[batch_idx:batch_idx + BATCH_SIZE]
            batch_start = batch_idx + 1
            batch_end = min(batch_idx + BATCH_SIZE, len(all_queries))
            
            logger.info(f"Processing batch {batch_start}-{batch_end}/{len(all_queries)} ({len(batch_queries)} queries)")
            batch_start_time = time.time()
            
            # Run this batch of 8 queries in parallel
            batch_results = await asyncio.gather(
                *[run_analysis_pipeline(query) for query in batch_queries],
                return_exceptions=True
            )
            
            batch_time = time.time() - batch_start_time
            logger.info(f"Batch {batch_start}-{batch_end} completed in {batch_time:.2f}s, processing and saving results...")
            
            # Track batch-level statistics
            batch_successful = 0
            batch_failed = 0
            
            # Process this batch's results and save to database immediately
            for result_idx, (query, result, (ticker, current_date)) in enumerate(zip(batch_queries, batch_results, batch_metadata), 1):
                global_idx = batch_idx + result_idx
                total_predictions += 1
                
                # Check if result is valid
                if isinstance(result, Exception):
                    logger.error(f"[{global_idx}/{len(all_queries)}] Pipeline exception for {ticker} on {current_date}: {str(result)}")
                    failed_predictions += 1
                    batch_failed += 1
                    continue
                
                if not isinstance(result, dict) or result.get("status") == "error":
                    logger.error(f"[{global_idx}/{len(all_queries)}] Pipeline failed for {ticker} on {current_date}: {result.get('error') if isinstance(result, dict) else 'Invalid result'}")
                    failed_predictions += 1
                    batch_failed += 1
                    continue
                
                # Extract final decision
                final_decision = result.get("final_decision", {})
                if not final_decision:
                    logger.error(f"[{global_idx}/{len(all_queries)}] No final decision for {ticker} on {current_date}")
                    failed_predictions += 1
                    batch_failed += 1
                    continue
                
                # Validate ticker matches
                result_ticker = final_decision.get("ticker", "")
                if result_ticker and result_ticker != ticker:
                    logger.warning(f"[{global_idx}/{len(all_queries)}] Ticker mismatch: expected {ticker}, got {result_ticker}")
                
                # Parse signal, confidence, and probability
                signal = final_decision.get("decision", "hold").lower()
                confidence_score = final_decision.get("confidence", 0.0)
                probability = final_decision.get("weighted_probability", 0.5)
                
                logger.info(f"[{global_idx}/{len(all_queries)}] {ticker} on {current_date}: signal={signal}, confidence={confidence_score:.2f}, prob={probability:.2f}")
                
                # Calculate forward return from ohlcv data (matching LSTM model definition)
                forward_return_positive = None
                forward_return_pct = None
                
                try:
                    async with pg_pool.acquire() as conn:
                        # Get closing price on prediction_date
                        start_price_result = await conn.fetchrow("""
                            SELECT close
                            FROM ohlcv
                            WHERE ticker = $1 AND DATE(ts) = $2
                            ORDER BY ts DESC
                            LIMIT 1
                        """, ticker, current_date)
                        
                        # Get closing price after period_days trading days
                        end_price_result = await conn.fetchrow("""
                            SELECT close
                            FROM ohlcv
                            WHERE ticker = $1 AND DATE(ts) > $2
                            ORDER BY ts ASC
                            LIMIT 1 OFFSET $3
                        """, ticker, current_date, period - 1)
                        
                        if start_price_result and end_price_result:
                            start_price = float(start_price_result['close'])
                            end_price = float(end_price_result['close'])
                            
                            # Calculate return percentage (close-to-close, matching LSTM)
                            forward_return_pct = ((end_price - start_price) / start_price) * 100
                            forward_return_positive = 1 if forward_return_pct > 0 else 0
                            
                            logger.info(f"[{global_idx}/{len(all_queries)}] {ticker} forward return: {forward_return_pct:.2f}% (positive={forward_return_positive})")
                        else:
                            logger.warning(f"[{global_idx}/{len(all_queries)}] {ticker}: Could not calculate forward return (missing price data)")
                
                except Exception as calc_error:
                    logger.error(f"[{global_idx}/{len(all_queries)}] Error calculating forward return for {ticker}: {calc_error}")
                
                # Insert into database
                try:
                    async with pg_pool.acquire() as conn:
                        await conn.execute("""
                            INSERT INTO backtest_signals (
                                backtest_start_date, backtest_end_date, prediction_date, period_days,
                                ticker, signal, confidence_score, probability,
                                forward_return_positive, forward_return_pct
                            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                            ON CONFLICT (backtest_start_date, backtest_end_date, prediction_date, ticker, period_days)
                            DO UPDATE SET
                                signal = EXCLUDED.signal,
                                confidence_score = EXCLUDED.confidence_score,
                                probability = EXCLUDED.probability,
                                forward_return_positive = EXCLUDED.forward_return_positive,
                                forward_return_pct = EXCLUDED.forward_return_pct,
                                created_at = CURRENT_TIMESTAMP
                        """, 
                            start_date_obj,
                            end_date_obj,
                            current_date,
                            period,
                            ticker,
                            signal,
                            float(confidence_score),
                            float(probability),
                            forward_return_positive,
                            forward_return_pct
                        )
                    
                    signals_saved += 1
                    successful_predictions += 1
                    batch_successful += 1
                    
                except Exception as db_error:
                    logger.error(f"Database error saving {ticker} on {current_date}: {db_error}")
                    failed_predictions += 1
                    batch_failed += 1
            
            # Log batch completion
            logger.info(f"Batch {batch_start}-{batch_end} saved: {batch_successful} successful, {batch_failed} failed")
        
        # Calculate final statistics
        total_time = time.time() - total_start_time
        
        logger.info(f"Backtest completed: {signals_saved} signals saved, {failed_predictions} failed, {total_time:.2f}s total")
        
        return {
            "backtest_start_date": start_date,
            "backtest_end_date": end_date,
            "period_days": period,
            "total_dates": len(all_dates),
            "total_tickers": len(tickers),
            "total_queries": len(all_queries),
            "successful_predictions": successful_predictions,
            "failed_predictions": failed_predictions,
            "total_time_seconds": round(total_time, 2),
            "average_time_per_query": round(total_time / len(all_queries), 2) if all_queries else 0,
            "signals_saved": signals_saved
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in backtest endpoint: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


# ============================================================================
# Run History Endpoints
# ============================================================================

@router.get("/history")
async def get_analysis_history(
    ticker: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    decision: Optional[str] = None,
    limit: int = 50,
    offset: int = 0
):
    """
    Get analysis run history with optional filters.
    
    This endpoint retrieves stored analysis results from the run history.
    
    Args:
        ticker: Filter by ticker symbol (e.g., 'NVDA')
        start_date: Filter runs after this date (ISO format: YYYY-MM-DD)
        end_date: Filter runs before this date (ISO format: YYYY-MM-DD)
        decision: Filter by decision type ('BUY', 'SELL', 'HOLD')
        limit: Maximum number of runs to return (default: 50, max: 200)
        offset: Number of runs to skip for pagination (default: 0)
        
    Returns:
        Dictionary with:
            - total: Total number of runs matching filters
            - count: Number of runs in this response
            - offset: Current offset
            - limit: Current limit
            - runs: List of analysis run objects
    
    Example:
        GET /agents/history?ticker=NVDA&decision=BUY&limit=10
    """
    try:
        # Validate limit
        if limit > 200:
            limit = 200
        
        # Get filtered runs (now async)
        runs = await list_runs(
            ticker=ticker,
            start_date=start_date,
            end_date=end_date,
            decision=decision,
            limit=limit,
            offset=offset
        )
        
        # Get total count (now async)
        total_count = await get_runs_count(ticker=ticker)
        
        logger.info(f"Retrieved {len(runs)} runs from history (total: {total_count})")
        
        return {
            "total": total_count,
            "count": len(runs),
            "offset": offset,
            "limit": limit,
            "runs": runs
        }
        
    except Exception as e:
        logger.error(f"Error retrieving history: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Error retrieving history: {str(e)}"
        )


@router.get("/history/{run_id}")
async def get_analysis_by_id(run_id: str):
    """
    Get a specific analysis run by its ID.
    
    Args:
        run_id: The unique identifier of the analysis run
        
    Returns:
        Complete analysis result object
        
    Example:
        GET /agents/history/abc-123-def-456
    """
    try:
        run = await get_run(run_id)
        
        if not run:
            raise HTTPException(
                status_code=404,
                detail=f"Analysis run not found: {run_id}"
            )
        
        logger.info(f"Retrieved run {run_id} from history")
        return run
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving run {run_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Error retrieving run: {str(e)}"
        )


@router.delete("/history/{run_id}")
async def delete_analysis_by_id(run_id: str):
    """
    Delete a specific analysis run by its ID.
    
    Args:
        run_id: The unique identifier of the analysis run to delete
        
    Returns:
        Success message
        
    Example:
        DELETE /agents/history/abc-123-def-456
    """
    try:
        success = await delete_run(run_id)
        
        if not success:
            raise HTTPException(
                status_code=404,
                detail=f"Analysis run not found: {run_id}"
            )
        
        logger.info(f"Deleted run {run_id} from history")
        return {"message": f"Successfully deleted run {run_id}"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting run {run_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Error deleting run: {str(e)}"
        )


@router.get("/history/stats/summary")
async def get_history_stats():
    """
    Get summary statistics about analysis runs.
    
    Returns:
        Dictionary with:
            - total_runs: Total number of runs
            - by_decision: Count by decision type
            - by_ticker: Count by ticker
            - top_tickers: Top 5 most analyzed tickers
            - recent_runs: Last 10 runs
    
    Example:
        GET /agents/history/stats/summary
    """
    try:
        stats = await get_summary_stats()
        logger.info(f"Retrieved history stats: {stats.get('total_runs')} total runs")
        return stats
        
    except Exception as e:
        logger.error(f"Error getting history stats: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Error getting stats: {str(e)}"
        )




