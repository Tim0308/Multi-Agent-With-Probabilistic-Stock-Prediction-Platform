import logging
import sys
import os
import time
import asyncio
from typing import Dict, Any

# Add agents directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'agents')))

from orchestrator import create_orchestrator_agent
from fundamental_agent import create_fundamental_agent
from sentiment_agent import create_sentiment_agent
from cio_agent import create_cio_agent

logger = logging.getLogger(__name__)


async def run_analysis_pipeline(
    user_query: str,
    model_name: str = "gemini-2.5-flash-lite-preview-09-2025"
) -> Dict[str, Any]:
    """
    Complete analysis pipeline that runs all agents in sequence.
    
    Pipeline flow:
    1. Orchestrator agent: Refine query, generate ML baseline, create plans for agents
    2. Fundamental agent: Fetch and analyze fundamental data (FRED, news, earnings, financials)
    3. Sentiment agent: Fetch and analyze sentiment data (tweets, reddit posts)
    4. CIO agent: Aggregate results and make final decision
    
    Args:
        user_query: User's query about stock analysis
                   Example: "Analyze the probability of Apple going up in the next 14 days"
        model_name: Gemini model to use (default: gemini-2.5-flash-lite-preview-09-2025)
    
    Returns:
        Dictionary containing:
            - user_query: Original user query
            - orchestrator_output: Output from orchestrator (refined query, plans, ML result)
            - fundamental_output: Output from fundamental agent
            - sentiment_output: Output from sentiment agent
            - final_decision: Final decision from CIO agent
            - status: "success" or "error"
    """
    
    try:
        # Start overall timer
        start_time = time.time()
        timings = {}
        
        logger.info(f"Starting analysis pipeline for query: {user_query}")
        
        # ============================================================================
        # Step 1: Orchestrator Agent - Refine query and create plans
        # ============================================================================
        logger.info("Step 1: Running orchestrator agent...")
        step_start = time.time()
        orchestrator = create_orchestrator_agent(model_name=model_name)
        orchestrator_result = await orchestrator.run(user_query)
        timings['orchestrator'] = time.time() - step_start
        
        if "error" in orchestrator_result:
            logger.error(f"Orchestrator failed: {orchestrator_result['error']}")
            return {
                "user_query": user_query,
                "error": f"Orchestrator failed: {orchestrator_result['error']}",
                "status": "error"
            }
        
        # Extract orchestrator outputs
        fundamental_plans = orchestrator_result.get("fundamental_plans", {}).get("queries", [])
        sentiment_plans = orchestrator_result.get("sentiment_plans", {}).get("queries", [])
        
        # Get ml context
        ml_result = orchestrator_result.get("ml_result")
        ml_context = ml_result.interpretation if ml_result else ""
        
        logger.info(f"Orchestrator completed:")
        logger.info(f"  - Refined query: {orchestrator_result.get('refined_query')}")
        logger.info(f"  - Ticker: {orchestrator_result.get('ticker')}")
        logger.info(f"  - Fundamental plans: {len(fundamental_plans)} queries")
        logger.info(f"  - Sentiment plans: {len(sentiment_plans)} queries")
        logger.info(f"  - Time taken: {timings['orchestrator']:.2f}s")
        
        # ============================================================================
        # Steps 2 & 3: Run Fundamental and Sentiment Agents in PARALLEL
        # ============================================================================
        logger.info("Steps 2 & 3: Running fundamental and sentiment agents in parallel...")
        parallel_start = time.time()
        
        # Create both agents
        fundamental_agent = create_fundamental_agent(model_name=model_name)
        sentiment_agent = create_sentiment_agent(model_name=model_name)
        
        # Run both agents concurrently using asyncio.gather
        fundamental_result, sentiment_result = await asyncio.gather(
            fundamental_agent.run(queries=fundamental_plans, ml_context=ml_context),
            sentiment_agent.run(queries=sentiment_plans, ml_context=ml_context)
        )
        
        parallel_time = time.time() - parallel_start
        
        # For timing breakdown, estimate individual times (actual parallel execution)
        # We'll show both the parallel time and note that they ran concurrently
        timings['fundamental'] = parallel_time  # Both ran in this time
        timings['sentiment'] = parallel_time    # Both ran in this time
        timings['parallel_execution'] = parallel_time
        
        fundamental_analysis = fundamental_result.get("final_analysis")
        if not fundamental_analysis:
            logger.warning("Fundamental agent did not produce final analysis")
            fundamental_analysis = {
                "ticker": orchestrator_result.get("ticker", "UNKNOWN"),
                "analysis": "No fundamental analysis available",
                "output": []
            }
        
        sentiment_analysis = sentiment_result.get("final_analysis")
        if not sentiment_analysis:
            logger.warning("Sentiment agent did not produce final analysis")
            sentiment_analysis = {
                "ticker": orchestrator_result.get("ticker", "UNKNOWN"),
                "analysis": "No sentiment analysis available",
                "output": []
            }
        
        logger.info(f"Parallel agent execution completed:")
        logger.info(f"  - Fundamental ticker: {fundamental_analysis.get('ticker')}")
        logger.info(f"  - Fundamental events: {len(fundamental_analysis.get('output', []))}")
        logger.info(f"  - Sentiment ticker: {sentiment_analysis.get('ticker')}")
        logger.info(f"  - Sentiment events: {len(sentiment_analysis.get('output', []))}")
        logger.info(f"  - Parallel execution time: {parallel_time:.2f}s")
        
        # ============================================================================
        # Step 4: CIO Agent - Aggregate and make final decision
        # ============================================================================
        logger.info("Step 4: Running CIO agent...")
        step_start = time.time()
        cio_agent = create_cio_agent(model_name=model_name)
        cio_result = await cio_agent.run(
            fundamental_result=fundamental_analysis,
            sentiment_result=sentiment_analysis,
            user_query=user_query
        )
        timings['cio'] = time.time() - step_start
        
        final_decision = cio_result.get("final_decision")
        if not final_decision:
            logger.error("CIO agent did not produce final decision")
            return {
                "user_query": user_query,
                "orchestrator_output": orchestrator_result,
                "fundamental_output": fundamental_result,
                "sentiment_output": sentiment_result,
                "error": "CIO agent did not produce final decision",
                "status": "error"
            }
        
        logger.info(f"CIO agent completed:")
        logger.info(f"  - Decision: {final_decision.get('decision')}")
        logger.info(f"  - Weighted probability: {final_decision.get('weighted_probability', 0):.2%}")
        logger.info(f"  - Confidence: {final_decision.get('confidence', 0):.2%}")
        logger.info(f"  - Time taken: {timings['cio']:.2f}s")
        
        # Calculate total time
        total_time = time.time() - start_time
        timings['total'] = total_time
        
        # ============================================================================
        # Return complete pipeline results
        # ============================================================================
        logger.info(f"Analysis pipeline completed successfully in {total_time:.2f}s")
        logger.info(f"  Breakdown: Orchestrator={timings['orchestrator']:.2f}s, "
                   f"Parallel(F+S)={timings['parallel_execution']:.2f}s, "
                   f"CIO={timings['cio']:.2f}s")
        logger.info(f"  Note: Fundamental and Sentiment agents ran concurrently")
        
        # Extract structured ML baseline from orchestrator result
        ml_result_obj = orchestrator_result.get("ml_result")
        ml_baseline_dict = {
            "horizon": ml_result_obj.horizon,
            "mean_return": ml_result_obj.mean_return,
            "std_dev": ml_result_obj.std_dev,
            "prob_positive": ml_result_obj.prob_positive,
            "prob_threshold": ml_result_obj.prob_threshold,
            "threshold_value": ml_result_obj.threshold_value
        } if ml_result_obj else None
        
        return {
            "user_query": user_query,
            "orchestrator_output": {
                "refined_query": orchestrator_result.get("refined_query"),
                "ticker": orchestrator_result.get("ticker"),
                "time_period": orchestrator_result.get("time_period"),
                "date_of_request": orchestrator_result.get("date_of_request"),
                "fundamental_plans": {
                    "queries": fundamental_plans
                },
                "sentiment_plans": {
                    "queries": sentiment_plans
                }
            },
            "ml_baseline": ml_baseline_dict,
            "fundamental_output": {
                "analysis": fundamental_analysis.get("analysis", ""),
                "output": fundamental_analysis.get("output", {}),
                "sources_used": fundamental_analysis.get("sources_used")
            },
            "sentiment_output": {
                "analysis": sentiment_analysis.get("analysis", ""),
                "output": sentiment_analysis.get("output", {}),
                "sources_breakdown": sentiment_analysis.get("sources_breakdown")
            },
            "final_decision": final_decision,
            "timings": {
                "orchestrator_ms": round(timings['orchestrator'] * 1000, 2),
                "parallel_execution_ms": round(timings['parallel_execution'] * 1000, 2),
                "fundamental_ms": round(timings['fundamental'] * 1000, 2),  # Same as parallel (ran concurrently)
                "sentiment_ms": round(timings['sentiment'] * 1000, 2),      # Same as parallel (ran concurrently)
                "cio_ms": round(timings['cio'] * 1000, 2),
                "total_ms": round(timings['total'] * 1000, 2)
            },
            "status": "success"
        }
        
    except Exception as e:
        logger.error(f"Error in analysis pipeline: {e}", exc_info=True)
        return {
            "user_query": user_query,
            "error": str(e),
            "status": "error"
        }
