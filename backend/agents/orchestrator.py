import os
import sys
import logging
from typing import Optional, Any, List, Dict
import asyncio
from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider
from google.oauth2 import service_account
from scipy.stats import norm
import logfire
from datetime import datetime
from baseline_agent import BaseAgent, AgentConfig

# Add db directory to path to import singleton accessor
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from db.connection import get_lstm_predictor

# Configure logfire
# logfire.configure(
#     send_to_logfire='if-token-present',
#     console=logfire.ConsoleOptions(verbose=True) if not os.getenv('LOGFIRE_TOKEN') else None
# )
logfire.configure(
    send_to_logfire=False)
logger = logging.getLogger(__name__)

# ============================================================================
# Data Models
# ============================================================================

class AgentContext(BaseModel):
    """Context for orchestrator agent"""
    refined_query: Optional[str] = None
    fundamental_plans: Optional[List[str]] = None
    sentiment_plans: Optional[List[str]] = None
    ml_ticker: Optional[str] = None
    
    class Config:
        arbitrary_types_allowed = True


class RefinedQuery(BaseModel):
    """Refined query with more details"""
    original_query: str = Field(..., description="The original user query")
    refined_query: str = Field(..., description="Refined query with more details including ticker, time period, and specific analysis requirements")
    ticker: str = Field(..., description="Stock ticker symbol extracted from the query")
    time_period: str = Field(..., description="Time period for analysis (e.g., '7 days', '1 month')")
    date_of_request: str = Field(..., description="Date when the analysis is requested")


class ReflectionResult(BaseModel):
    """Result from reflection evaluation"""
    is_satisfactory: bool = Field(..., description="True if the refined query properly includes the date from the original query, False otherwise")
    reason: Optional[str] = Field(None, description="Brief explanation of why it's satisfactory or not")


class Plans(BaseModel):
    """Plans for agents"""
    queries: List[str] = Field(..., description="List of queries for agent to fetch data and perform analysis")


class MLResult(BaseModel):
    """ML model result with probability calculation details"""
    ticker: str = Field(..., description="Stock ticker for ML inference")
    time_period: str = Field(..., description="Time period (e.g., '7 days', '14 days')")
    horizon_key: str = Field(..., description="Horizon key for ML model (e.g., '7d', '14d', '30d')")
    threshold: float = Field(..., description="Return threshold for probability calculation (e.g., 0.0 for 'going up', 0.05 for '5% up')")
    direction: str = Field(..., description="Direction: 'above' for going up, 'below' for going down")


class MLProbabilityResult(BaseModel):
    """Structured ML probability result for agents"""
    horizon: str = Field(..., description="Time horizon (e.g., '7d', '14d', '30d')")
    mean_return: float = Field(..., description="Predicted mean return as decimal (e.g., 0.05 for 5%)")
    std_dev: float = Field(..., description="Standard deviation of return as decimal")
    prob_positive: float = Field(..., description="Probability of positive return (baseline)")
    prob_threshold: float = Field(..., description="Probability of exceeding the specific threshold asked")
    threshold_value: float = Field(..., description="The threshold value asked about (e.g., 0.05 for 5%)")
    interpretation: str = Field(..., description="Human-readable interpretation for agents")


# ============================================================================
# Orchestrator Agent Implementation
# ============================================================================

class OrchestratorAgent(BaseAgent):
    """
    Orchestrator agent that coordinates fundamental and sentiment agents
    """
    
    def __init__(self, config: AgentConfig):
        super().__init__(config)

        self.model = GoogleModel(self.model_name, provider=self.provider)
        
        # Create agent WITHOUT MCP servers - orchestrator doesn't need database access
        self.agent = Agent(
            self.model,
            deps_type=AgentContext,
            system_prompt=self._get_system_prompt(),
            instrument=True  # Enable logfire instrumentation
        )
        
        # No tools registered - orchestrator uses regular methods called explicitly in run()
    
    def _get_system_prompt(self) -> str:
        """Get the system prompt for the orchestrator agent"""
        return """
        You are an orchestrator agent that coordinates analysis tasks for stock market analysis.
        
        Your role is to help refine user queries and create execution plans for analysis agents.
        Be thorough and provide clear, actionable plans according to examples and instructions given.
        """
    
    async def refine_query(self, user_query: str) -> Dict[str, Any]:
        """
        Refine the user query to extract key details and make it more specific
        
        Args:
            user_query: Original user query
            
        Returns:
            Dictionary with refined query details
        """
        
        prompt = f"""
        Analyze this user query and extract key details:
        
        User Query: "{user_query}"
        
        Extract:
        1. Stock ticker symbol (if mentioned or implied)
        2. Time period for analysis (if mentioned, otherwise suggest appropriate period)
        3. Refined query with all details made explicit
        4. Date of the analysis request in terms of YYYY-MM-DD

        IMPORTANT:
        - If ticker is not mentioned, try to infer from context.
        - If time period is not mentioned, suggest an appropriate period based on analysis type, e.g. 1 day, 7 days, 14 days, 30 days.
        - Do NOT make up any new details for the refined query; only clarify existing information.
        - You MUST include the date of request as today's date in YYYY-MM-DD format.
        - If the user query does not contain a date, use this date {datetime.today().strftime('%Y-%m-%d')}
        """
        
        result = await self.agent.run(
            prompt,
            output_type=RefinedQuery,
            toolsets=[]  # No tools needed for this call
        )
        
        refined = result.output
        
        return {
            "original_query": refined.original_query,
            "refined_query": refined.refined_query,
            "ticker": refined.ticker,
            "time_period": refined.time_period,
            "date_of_request": refined.date_of_request
        }
    
    async def reflect_refine_query(self, user_query: str, refined_query: str) -> bool:
        """
        Reflect on the refined query to check if it properly includes the date.
        
        Args:
            user_query: Original user query
            refined_query: Refined query to evaluate
            
        Returns:
            Boolean indicating if the refined query is satisfactory
        """
        
        prompt = f"""
Evaluate if the refined query properly includes the date from the original query.

Original Query: {user_query}
Refined Query: {refined_query}

Criteria for satisfaction:
1. If the original query contains a date, the refined query MUST also contain a date"
2. The date in the refined query MUST match the date in the original query (if present)
3. The refined query preserves all temporal context from the original query

Determine if the refined query is satisfactory and provide a brief reason.
"""
        
        try:
            # Create a simple agent for reflection with structured output
            reflection_agent = Agent(
                self.model,
                system_prompt="You are a reflection agent that evaluates query refinement quality.",
                instrument=False  # Don't log reflection calls
            )
            
            # Run reflection with structured output
            result = await reflection_agent.run(prompt, output_type=ReflectionResult)
            
            reflection = result.output
            logger.info(f"Reflection: {reflection.is_satisfactory} - {reflection.reason}")
            
            return reflection.is_satisfactory
            
        except Exception as e:
            logger.error(f"Error in reflection: {e}", exc_info=True)
            # On error, assume unsatisfactory to trigger retry
            return False
    
    async def fundamental_plans(self, refined_query: str, ticker: str) -> Dict[str, Any]:
        """
        Create execution plans for fundamental agent
        
        Args:
            refined_query: Refined user query
            ticker: Stock ticker symbol
            
        Returns:
            Dictionary with list of queries for fundamental agent
        """
        
        prompt = f"""
        Create a detailed execution plan for the fundamental analysis agent.
        
        Refined Query: {refined_query}
        Ticker: {ticker}
        
        Generate a list of specific queries for the fundamental agent to:
        1. Fetch relevant FRED economic data from PostgreSQL (specify date ranges)
        2. Fetch relevant company data from the two databases, postgres (FRED data) and mongo (earnings, income statements, news)
        3. Perform final analysis to answer the user's question
        
        RULES FOR QUERY GENERATION:
        1. You MUST prevent data-leakage, i.e. do NOT use any data from after or on the date of request
        2. You MUST include fetch data queries for FRED daily and monthly data. FRED daily data daterange will be the same as the time period of the request. FRED monthly data daterange will be the most recent three months.
        3. For news fetching, the date range will also be the same as the time period of the request.
        4. For earnings and income statements, fetch the 2 most recent reports on or before the date of request.
        5. Always include earnings transcript fetching after the fetch quarterly earnings step as shown in the example.
        5. In the final analysis step, include the date of request as today's date. Include the words "Analyze the probability..." and the time period.
        Each query should be specific and actionable. An example plan would look like this for the request "Today is 2025-03-20. What is the probability of NVDA going up in the next 7 days?":
        
        [
        "Fetch FRED daily data from 2025-03-13 to 2025-03-20 from postgres",
        "Fetch FRED monthly data from 2025-01 to 2025-03 from postgres",
        "Fetch news articles about NVDA from 2025-03-13 to 2025-03-20 from mongo",
        "Fetch the 2 most recent quarterly earnings for NVDA on or before 2025-03-20 from mongo",
        "Fetch the 2 most recent income statements for NVDA on or before 2025-03-20 from mongo",
        "Fetch the most recent earnings transcript for NVDA on or before 2025-03-20, you MUST use the fetch_recent_earnings_transcript tool",
        "Today is 2025-03-20, Analyze the probability of NVDA going up in the next 7 days, you MUST use the analyze_data tool"
        ]

        You MUST follow the example format exactly to ensure proper data fetching and analysis. Use the correct dates and date ranges based on the date provided in the refined query.
        """
        
        result = await self.agent.run(
            prompt,
            output_type=Plans,
            toolsets=[]  # No tools needed for this call
        )
        
        plans = result.output
        
        return {
            "queries": plans.queries,
            "total_queries": len(plans.queries)
        }
    
    async def sentiment_plans(self, refined_query: str, ticker: str) -> Dict[str, Any]:
        """
        Create execution plans for sentiment agent
        
        Args:
            refined_query: Refined user query
            ticker: Stock ticker symbol
            
        Returns:
            Dictionary with list of queries for sentiment agent
        """
        
        prompt = f"""
        Create a detailed execution plan for the fundamental analysis agent.
        
        Refined Query: {refined_query}
        Ticker: {ticker}
        
        Generate a list of specific queries for the fundamental agent to:
        1. Fetch relevant tweets data from PostgreSQL (specify date ranges)
        2. Fetch relevant reddit posts from PostgresSQL (specify date ranges)
        3. Perform final analysis to answer the user's question
        
        RULES FOR QUERY GENERATION:
        1. You MUST prevent data-leakage, i.e. do NOT use any data from after the date of request
        2. You MUST include fetch data queries for tweets and reddit posts. Their dateranges will be the same as the time period of the request.
        3. In the final analysis step, include the date of request as today's date. Include the words "Analyze the probability..." and the time period.
        Each query should be specific and actionable. An example plan would look like this for the request "Today is 2025-02-22. What is the probability of RDDT going up in the next 7 days?":
        
        [
        "Fetch the latest 500 tweets about RDDT from 2025-02-14 to 2025-02-22 from postgres",
        "Fetch the latest 100 reddit posts about RDDT from 2025-02-14 to 2025-02-22 from postgres",
        "Today is 2025-02-22, Analyze the probability of RDDT going up in the next 7 days"
        ]

        You MUST follow the example format exactly to ensure proper data fetching and analysis. Use the correct dates and date ranges based on the date provided in the refined query.
        """
        result = await self.agent.run(
            prompt,
            output_type=Plans,
            toolsets=[]  # No tools needed for this call
        )
        
        plans = result.output
        
        return {
            "queries": plans.queries,
            "total_queries": len(plans.queries)
        }
    
    async def get_ml_result(self, refined_query: str, ticker: str, time_period: str, date_of_request: str) -> MLProbabilityResult:
        """
        Get ML model inference result and convert to the specific probability the user is asking for.
        
        This function:
        1. Uses LLM to parse what probability the user wants (e.g., "going up", "5% up", "drop 3%")
        2. Calls LSTM model to get mean/variance predictions
        3. Calculates the exact probability requested using normal distribution
        
        Args:
            refined_query: Refined user query
            ticker: Stock ticker symbol
            time_period: Time period string (e.g., "7 days", "14 days")
            date_of_request: Date of the analysis request
            
        Returns:
            MLProbabilityResult with the specific probability requested
        """
        
        # Step 1: Use LLM to parse what probability user is asking for
        parse_prompt = f"""
        Analyze this query and extract the exact probability question being asked:
        
        Query: "{refined_query}"
        Time period: {time_period}
        
        Determine:
        1. The time horizon in ML format (map to one of: '1d', '7d', '14d', '30d')
           - "1 day" or "tomorrow" -> '1d'
           - "7 days" or "a week" or "next week" -> '7d'
           - "14 days" or "2 weeks" or "two weeks" -> '14d'
           - "30 days" or "a month" or "next month" -> '30d'
           - If the time period does not match any of these, choose the closest one.
           
        2. The return threshold being asked about:
           - "going up" or "positive" or "gain" -> 0.0 (any positive return)
           - "going down" or "negative" or "loss" -> 0.0 (but direction is 'below')
           - "5% up" or "gain 5%" -> 0.05
           - "10% increase" -> 0.10
           - "drop 3%" or "fall 3%" or "3% down" -> -0.03 (convert to positive and use 'below')
           
        3. Direction: 'above' if asking about going up/gains, 'below' if asking about going down/losses
        
        Examples:
        - "probability of AAPL going up in 7 days" -> horizon='7d', threshold=0.0, direction='above'
        - "chance of NVDA gaining 5% in 2 weeks" -> horizon='14d', threshold=0.05, direction='above'
        - "will TSLA drop 3% in a month" -> horizon='30d', threshold=0.03, direction='below'
        - "MSFT going down next week" -> horizon='7d', threshold=0.0, direction='below'
        """
        
        result = await self.agent.run(
            parse_prompt,
            output_type=MLResult,
            toolsets=[]
        )
        
        ml_query = result.output
        
        # Get singleton LSTM predictor (loaded once, reused for all queries)
        predictor = await get_lstm_predictor()
        predictions = predictor.predict(ticker, date_of_request)
        
        # Get the prediction for the relevant horizon
        horizon_pred = predictions[ml_query.horizon_key]
        mean = horizon_pred['mean']
        variance = horizon_pred['variance']
        std = variance ** 0.5
                
        
        if ml_query.direction == 'above':
            # P(return > threshold)
            probability = 1 - norm.cdf(ml_query.threshold, loc=mean, scale=std)
            question_interpretation = f"probability of return exceeding {ml_query.threshold*100:+.1f}%"
        else:  # below
            # P(return < -threshold) for losses
            probability = norm.cdf(-ml_query.threshold, loc=mean, scale=std)
            question_interpretation = f"probability of return falling below {-ml_query.threshold*100:+.1f}%"
        
        # Calculate baseline probability of any positive return (P(return > 0))
        prob_positive = 1 - norm.cdf(0, loc=mean, scale=std)
        
        # Step 4: Generate interpretation for agents
        interpretation = f"""
ML Model Baseline Analysis for {ticker} over {time_period}:

QUESTION: {question_interpretation}
ML PREDICTED PROBABILITY: {probability:.1%}

How the probability was calculated:
- Predicted mean return: {mean*100:+.2f}%
- Standard deviation: {std*100:.2f}%
- Distribution: Normal(μ={mean:.4f}, σ={std:.4f})

The ML model predicts this based on {ml_query.horizon_key} historical patterns from the 60-day lookback window.

"""
        
        return MLProbabilityResult(
            horizon=ml_query.horizon_key,
            mean_return=mean,
            std_dev=std,
            prob_positive=prob_positive,
            prob_threshold=probability,
            threshold_value=ml_query.threshold,
            interpretation=interpretation
        )
    
    async def run(self, user_query: str, **kwargs) -> Dict[str, Any]:
        """
        Main run loop for the orchestrator agent.
        Takes a user query and creates plans for fundamental and sentiment agents.
        
        Args:
            user_query: Single user query string
            **kwargs: Additional parameters
            
        Returns:
            Dictionary containing:
                - refined_query: Refined version of user query
                - fundamental_plans: Plans for fundamental agent
                - sentiment_plans: Plans for sentiment agent
                - ml_result: ML model result (currently just ticker)
        """
        
        # Retry configuration
        max_retries = 4
        
        try:
            # Step 1: Refine the query with reflection retry
            refined_result = None
            retry_count = 0
            
            while retry_count <= max_retries:
                try:
                    logger.info(f"Query refinement attempt {retry_count + 1}/{max_retries + 1}")
                    refined_result = await self.refine_query(user_query)
                    
                    # Check reflection
                    is_satisfactory = await self.reflect_refine_query(
                        user_query,
                        refined_result["refined_query"]
                    )
                    
                    if is_satisfactory or retry_count == max_retries:
                        # Accept the result
                        logger.info(f"Query refinement completed on attempt {retry_count + 1}")
                        break
                    else:
                        # Retry
                        retry_count += 1
                        logger.warning(f"Reflection failed, retrying ({retry_count}/{max_retries})")
                        
                        # Exponential backoff before retrying
                        await self.exponential_backoff(retry_count - 1)
                
                except Exception as e:
                    logger.error(f"Error during query refinement (attempt {retry_count + 1}): {e}", exc_info=True)
                    
                    if retry_count == max_retries:
                        # Max retries reached, raise error
                        raise ValueError(f"Failed to refine query after {max_retries + 1} attempts: {e}")
                    else:
                        # Retry
                        retry_count += 1
                        logger.warning(f"Retrying due to error ({retry_count}/{max_retries})")
                        # Exponential backoff before retrying
                        await self.exponential_backoff(retry_count - 1)
            
            # Ensure we have a valid result
            if refined_result is None:
                raise ValueError(f"Failed to refine query after {max_retries + 1} attempts")
            
            # Step 2: Get ML result
            ml_result = await self.get_ml_result(
                refined_result["refined_query"],
                refined_result["ticker"],
                refined_result["time_period"],
                refined_result["date_of_request"]
            )
            
            # Step 3: Create fundamental plans
            fundamental_result = await self.fundamental_plans(
                refined_result["refined_query"],
                refined_result["ticker"]
            )
            
            # # Step 4: Create sentiment plans
            sentiment_result = await self.sentiment_plans(
                refined_result["refined_query"],
                refined_result["ticker"]
            )
            
            # Prepare final response
            final_response = {
                "user_query": user_query,
                "refined_query": refined_result["refined_query"],
                "ticker": refined_result["ticker"],
                "time_period": refined_result["time_period"],
                "date_of_request": refined_result["date_of_request"],
                # "analysis_type": refined_result["analysis_type"],
                "fundamental_plans": fundamental_result,
                "sentiment_plans": sentiment_result,
                "ml_result": ml_result
            }
            
            return final_response
            
        except Exception as e:
            logger.error(f"Error in orchestrator run: {e}", exc_info=True)
            return {
                "user_query": user_query,
                "error": str(e),
                "status": "error"
            }



# ============================================================================
# Factory Function
# ============================================================================

def create_orchestrator_agent(
    model_name: str = "gemini-2.5-flash-lite-preview-09-2025"
) -> OrchestratorAgent:
    """
    Factory function to create an OrchestratorAgent instance
    
    Args:
        model_name: Gemini model name
        
    Returns:
        OrchestratorAgent instance ready to coordinate analysis
    """
    config = AgentConfig(
        name="OrchestratorAgent",
        description="Coordinates fundamental and sentiment analysis agents",
        model_name=model_name
    )
    return OrchestratorAgent(config)
