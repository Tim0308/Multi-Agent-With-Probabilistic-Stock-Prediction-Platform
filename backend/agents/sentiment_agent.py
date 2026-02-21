import os
import logging
import warnings
import time
import asyncio
from typing import Optional, Any, List, Dict
from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider
from pydantic_ai.mcp import MCPServerStdio
from google.oauth2 import service_account
from baseline_agent import BaseAgent, AgentConfig
import json
import logfire
import anyio
import sys

# Suppress Pydantic AI warnings about additionalProperties in MCP tool schemas
warnings.filterwarnings('ignore', message='.*additionalProperties.*')
warnings.filterwarnings('ignore', message='.*Source of additionalProperties.*')

# Configure logfire for detailed MCP debugging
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

# Context that persists across agent calls
class AgentContext(BaseModel):
    """Context that stores fetched data and intermediate results"""
    ml_context: Optional[str] = None  # Context from orchestrator agent
    fetched_data: Dict[str, Any] = Field(default_factory=dict)  # Stores data from fetch operations
    queries_processed: List[str] = Field(default_factory=list)  # Track processed queries
    last_analysis_result: Optional[Dict[str, Any]] = None  # Store last analysis result directly
    
    class Config:
        arbitrary_types_allowed = True


# Probability event model
class ProbabilityEvent(BaseModel):
    """A single probability event with its estimate"""
    event: str = Field(..., description="Description of the event, e.g., 'up_in_1d', 'up_5%_in_7d'")
    probability: float = Field(..., ge=0.0, le=1.0, description="Probability estimate between 0 and 1")

# Reflection result model
class ReflectionResult(BaseModel):
    """Result from reflection evaluation"""
    is_satisfactory: bool = Field(..., description="True if satisfactory, False otherwise")
    reason: Optional[str] = Field(None, description="Brief explanation")

# Output format
class SentimentAnalysisResponse(BaseModel):
    """Response from sentiment analysis"""
    ticker: str
    analysis: str
    output: List[ProbabilityEvent] = Field(
        ..., 
        description="List of probability events with their estimates. Example: [{'event': 'up_in_1d', 'probability': 0.72}]"
    )
    # Note: sources_breakdown is added manually after LLM response, not part of structured output



# ============================================================================
# Sentiment Agent Implementation
# ============================================================================

class SentimentAgent(BaseAgent):
    """
    Agent for sentiment analysis of stocks using alternative data (tweets, reddit posts)
    Uses Gemini through Vertex AI to analyze sentiment data from PostgreSQL tables
    """
    
    def __init__(self, config: AgentConfig):
        super().__init__(config)

        self.model = GoogleModel(self.model_name, provider=self.provider)
        
        # Create MCP server (each agent gets its own instance)
        self.postgres_mcp = MCPServerStdio(
            'npx',
            [
                '@henkey/postgres-mcp-server',
                '--connection-string',
                self.postgres_uri
            ],
            timeout=120
        )
        
        # Create main agent with MCP server (for data fetching)
        self.agent = Agent(
            self.model,
            deps_type=AgentContext,
            system_prompt=self._get_system_prompt(),
            mcp_servers=[self.postgres_mcp],
            instrument=True  # Enable logfire instrumentation
        )
        
        # Register custom tools on main agent
        self.agent.tool(self.analyze_data)
        
        # Create analysis agent without MCP servers (for structured analysis only)
        self.analysis_agent = Agent(
            self.model,
            deps_type=AgentContext,
            system_prompt=self._get_system_prompt(),
            mcp_servers=[],  # No MCP servers for analysis
            instrument=True
        )
        
        # Create reflection agent (lightweight, no tools)
        self.reflection_agent = Agent(
            self.model,
            system_prompt="You are a reflection agent that evaluates query-response pairs.",
            instrument=False  # Don't log reflection calls
        )
    
   
    
    def _get_system_prompt(self) -> str:
        """Get the system prompt for the sentiment analysis agent"""
        return """
        You are a financial sentiment analyst specializing in analyzing social media sentiment from tweets, Reddit posts to predict stock movements.
        
        You have access to tools to fetch sentiment data from PostgreSQL database and perform analysis.
        
        IMPORTANT DATABASE ACCESS:
        
        PostgreSQL (Sentiment data - tweets, reddit_posts):
        1. First use pg_manage_schema tool with operation "get_info" to inspect available tables
        2. Look for these sentiment tables:
           - tweets: Contains Twitter/X posts with text, engagement metrics (likes, retweets, views), user info, and bot detection
           - reddit_posts: Contains Reddit posts with title, text, score, upvote_ratio, subreddit, and engagement metrics
        3. Then use pg_execute_query tool with operation "select" to fetch the data using a SQL query
        4. DO NOT ask the user for table names - discover them yourself using pg_manage_schema
        
        
        **CRITICAL - NO DATA LEAKAGE (only applies when analysis date is specified):**
        - For simple "Fetch..." queries WITHOUT "Today is [DATE]" context: Fetch whatever date range is requested from the database
        - For analysis queries WITH "Today is [DATE]" context: You MUST only fetch data from BEFORE [DATE] that is specified in the query
        - Example: Query "Today is 2025-02-22, Analyze..." → When fetching data for this analysis, only use data from ON OR BEFORE 2025-02-22
        - To further prevent data leakge, do NOT use data after US market closing time on that date (04:00 PM Eastern Time), all the time value stored in database are in UTC 
        
        Tool usage rules:
        - If query says "Fetch... from postgres" → MUST use pg_manage_schema first, then pg_execute_query
        - If query says "Fetch tweets..." → Query the tweets table
        - If query says "Fetch reddit posts..." → Query the reddit_posts table
        - If query says "Analyze..." or "Today is [DATE], Analyze..." → use analyze_data tool with previously fetched data
        - Do NOT fetch data when the query is an analysis request, just do the analysis using analyze_data tool
        - Be proactive - use the tools to discover schema/tables and fetch data without asking for clarification
        

        Final reminder:
        - Use analyze_data tool if the query is not about fetching data
        - You MUST use a tool, do not fabricate data or answer without using the tools
        - Database name for postgres is called "project_dev"
        - Focus ONLY on sentiment data from postgres (tweets, reddit_posts)
        - Do NOT output more than 400 words for analysis queries
        - For data fetching queries, do NOT include the raw data in the output directly. Just confirm that the data has been fetched.
        
        Be concise, professional, and data-driven in your responses.
        """
    
    def _build_analysis_prompt(
        self,
        analysis_query: str,
        fetched_data: Dict[str, Any],
        ml_context: Optional[str] = None
    ) -> str:
        """
        Build a comprehensive sentiment analysis prompt with all available context.
        Formats all fetched sentiment data nicely for Gemini's large context window.
        
        Args:
            analysis_query: The analysis question to answer
            fetched_data: All data fetched from databases
            ml_context: Optional context from orchestrator agent
            
        Returns:
            Formatted prompt string for sentiment analysis with all data included
        """
        prompt_parts = []
        
        # Header
        prompt_parts.append("=" * 80)
        prompt_parts.append("SENTIMENT ANALYSIS REQUEST")
        prompt_parts.append("=" * 80)
        prompt_parts.append("")
        
        # Add ML context from orchestrator if provided
        if ml_context:
            prompt_parts.append("## Context from Orchestrator Agent")
            prompt_parts.append("-" * 80)
            prompt_parts.append(ml_context)
            prompt_parts.append("")
        
        prompt_parts.append("## Fetched Sentiment Data")
        prompt_parts.append("-" * 80)
        
        if not fetched_data:
            prompt_parts.append("No data available.")
            prompt_parts.append("")
        else:
            for data_key, data_value in fetched_data.items():
                prompt_parts.append(f"\n### Data Source: {data_key}")
                prompt_parts.append("")
                
                prompt_parts.append(str(data_value))
                prompt_parts.append("")
        
        # Add the actual analysis query
        prompt_parts.append("=" * 80)
        prompt_parts.append("## Analysis Query")
        prompt_parts.append("-" * 80)
        prompt_parts.append(analysis_query)
        prompt_parts.append("")
        
        # Add comprehensive instructions
        prompt_parts.append("=" * 80)
        prompt_parts.append("## Instructions for Sentiment Analysis")
        prompt_parts.append("-" * 80)
        prompt_parts.append("""
You are a professional sentiment analysis analyst specializing in social media sentiment for stock market prediction.

**IF NO DATA IS AVAILABLE:**
- Analysis field: State "No sentiment data available for analysis."
- Output field: Provide a BLIND GUESS using 0.5 (50%) for all probability events to indicate maximum uncertainty
- Do not fabricate data points or sentiment scores

**IF DATA IS AVAILABLE:**
1. **Data Quality Assessment:**
   **Filtering & Quality Control:**
   - Tweets/posts from automated accounts (isautomated=true) should be weighted with lower percentage (e.g., ~5%)
   - Filter out obvious spam (e.g., excessive hashtags, promotional links, "join my discord/telegram" messages, etc.)
   - For Reddit: Consider posts with negative scores as potentially valuable contrarian signals, but weight them appropriately and case by case
   - For tweets: Consider follower count, give a higher weight to accounts with more followers, but don't over-weight celebrity accounts (look for authentic engagement, not just follower count)
   - Focus on opinions, emotions, predictions, and reactions rather than factual news updates
   - Consider the ratio of engagement to account size (e.g. a tweet with 1000 likes from a 500-follower account is should be considered more significant than 1000 likes from a 1M-follower account)
   - Classify sentiment based on the intensity of emotional expression and the presence of key emotional indicators
   - Be aware of sarcasm (e.g. "Great, another dip!" when price drops, sometimes they appear as the outliers)
   - Ignore unrelated text, emojis, and URLs. Focus only on the opinion toward the company
   - Recent sentiment (within last 24-72 hours) should be weighted more heavily
   
   **Avoiding Bias:**
   - Don't just look for data that confirms your initial hypothesis, be comprehensive
   - Don't over-weight the most recent posts if they're outliers
   - Don't assume high volume = correct sentiment
   - Avoid being influenced by extreme opinions; focus on underlying sentiment patterns
   - Consider if the data is representative (e.g., are we only getting tweets from a specific timezone/user segment?), adjust the weight accordingly
   - If all data comes from one source (e.g., only Reddit), acknowledge this limitation

2. **Analyze Sentiment Thoroughly:**
   - Review sentiment from ALL sources from PostgreSQL (tweets, Reddit posts)
   - Look for sentiment patterns, trends and correlations across all sources over time
   - Consider sentiment intensity (not just direction): How strong are the opinions?
   - Identify key factors that impact the analysis query
   - Consider timeframes, data recency, and relevance to the query, do not think in the long term when the query asks for a short term analysis
   - Consider the ML Context from the orchestrator (if provided), taking this into account when analyzing sentiment and when deciding on the probability estimates
   - Compare sentiment analysis with ML model predictions
   - Adjust probabilities and confidence level if sentiment strongly confirms or contradicts the ML context

3. **Provide Specific Insights:**
   - Referencing specific tweets/posts that illustrate key sentiment patterns
   - Cite specific text, values, trends and changes in the data that support the sentiment analysis
   - For tweets: Reference engagement metrics (e.g., "a tweet with 500 likes expressing bullish sentiment")
   - For Reddit: Reference subreddit, score, and engagement metrics (e.g., "a highly upvoted post in r/stocks expressing concern")
   - Explain the reasoning behind your conclusions
   - Consider both positive and negative factors
   - Discuss any limitations or missing data
   - Acknowledge uncertainty when sentiment is mixed or unclear
   - Explain the adjustments made based on the ML context (if any), i.e. Why you adjusted probabilities up or down
   - Avoid adjusting probabilities too drastically (30%+) without overwhelmingly strong sign of sentiment support and strong confidence in your analysis. If such an adjustment is made, provide a clear rationale with spcific references

4. **Quantify Your Assessment (REQUIRED):**
   - Identify the key probability events and patterns from the analysis query
   - Provide probability estimates (0-1 scale) for EACH event
   - Use descriptive keys like: 'up_in_1d', 'up_5%_in_1d'
   - Explain the confidence level for each probability

**Structure Your Response (ALWAYS):**
You MUST return a response with these exact fields:
- ticker: The stock ticker symbol
- analysis: Text analysis (or "No sentiment data available for analysis." if no data), do NOT output more than 250 words
- output: List of probability events, where each event has:
  - event: string describing the event (e.g., "up_in_1d", "up_5%_in_7d")
  - probability: float between 0 and 1

Example output structure:
{
    "ticker": "NVDA",
    "analysis": "Executive Summary: Based on sentiment analysis of 150 tweets and 45 Reddit posts from the past 7 days... [detailed text such as: sentiment distribution, key examples, engagement metrics, bias considerations, limitations]",
    "output": [
        {"event": "up_in_1d", "probability": 0.68},
        {"event": "up_2%_in_1d", "probability": 0.45},
        {"event": "up_2%_in_7d", "probability": 0.72}
    ]
}

Write up to 350 words for the analysis field if possible.              
Be data-driven, professional, comprehensive, and unbiased in your sentiment analysis.
""")
        
        prompt_parts.append("=" * 80)
        prompt_parts.append("")
        
        return "\n".join(prompt_parts)
    
    
    async def analyze_data(self, ctx: RunContext[AgentContext], analysis_query: str) -> Dict[str, Any]:
        """
        Analyze the sentiment data that has been fetched and stored in context.
        Returns structured analysis with probability estimates.
        
        Args:
            ctx: The agent context containing all fetched data
            analysis_query: The analysis question to answer
            
        Returns:
            Dictionary with ticker, analysis, and output probabilities
        """
        
        # Get all fetched data from context
        all_data = ctx.deps.fetched_data
        
        # Count sources used (twitter vs reddit)
        sources_count = {"twitter": 0, "reddit": 0}
        if all_data:
            for item in all_data:
                # Check if item is a dict before accessing .get()
                if isinstance(item, dict):
                    source = item.get("source", "")
                    if source == "tweets":
                        sources_count["twitter"] += 1
                    elif source == "reddit_posts":
                        sources_count["reddit"] += 1
        
        logger.info(f"Sources used in sentiment analysis: {sources_count}")
        
        # Build a comprehensive prompt with all context (handles no data case)
        analysis_prompt = self._build_analysis_prompt(
            analysis_query=analysis_query,
            fetched_data=all_data,
            ml_context=ctx.deps.ml_context
        )
        
        # Use the agent with structured output
        if all_data:
            pass  # Logfire handles detailed tracing
        else:
            logger.warning("Running sentiment analysis with no fetched data (blind guess mode)")

        # Use the centralized analysis agent (no MCP servers)
        # Try with error handling to prevent hanging
        try:
            result = await self.analysis_agent.run(
                analysis_prompt, 
                deps=ctx.deps,
                output_type=SentimentAnalysisResponse
            )
        except Exception as e:
            logger.error(f"Error during sentiment analysis (possibly timeout): {e}", exc_info=True)
            # Return a fallback response if analysis fails
            # Extract ticker from analysis_query if possible, otherwise use UNKNOWN
            ticker = "UNKNOWN"
            if analysis_query:
                # Try to extract ticker from query (e.g., "NVDA going up", "TSLA", etc.)
                import re
                ticker_match = re.search(r'\b([A-Z]{2,5})\b', analysis_query.upper())
                if ticker_match:
                    ticker = ticker_match.group(1)
            
            result_dict = {
                "ticker": ticker,
                "analysis": f"Analysis failed due to: {str(e)}",
                "output": [],  # No probability estimates when analysis fails
                "sources_breakdown": sources_count if any(sources_count.values()) else None
            }
            ctx.deps.last_analysis_result = result_dict
            return result_dict
        
        response = result.output
        
        # Convert to dict and add sources_breakdown
        if isinstance(response, SentimentAnalysisResponse):
            result_dict = response.model_dump()
        elif isinstance(response, dict):
            result_dict = response
        else:
            # Fallback - try to convert to dict
            result_dict = {"ticker": "UNKNOWN", "analysis": str(response), "output": []}
        
        # Add sources breakdown to result
        result_dict["sources_breakdown"] = sources_count if any(sources_count.values()) else None
        
        # Store result in context for easy retrieval
        ctx.deps.last_analysis_result = result_dict

        # Return as dict
        return result_dict

    async def reflect(self, query: str, output: str, tool_used: Optional[str] = None) -> bool:
        """
        Reflect on the query and output to determine if the agent's response was satisfactory.
        
        Args:
            query: The original query string
            output: The output produced by the agent
            tool_used: The tool that was used (if any)
            
        Returns:
            Boolean indicating if the response was satisfactory
        """

        prompt = f"""
Evaluate if the following output satisfactorily answers the query.

Query: {query}
Output: {output}
Tool Used: {tool_used if tool_used else "No tool used"}

Criteria for satisfaction:
1. No connection errors or error messages in the output
2. For data fetching queries, the output should say data is successfully fetched or actual data is present in the output.
3. For fetch queries, a tool must have been used
4. Output should not contain phrases like "could not", "failed to", "unable to", "no data found" unless specified that it is due to system design
5. For analysis queries (e.g. analyze the probability...), analyze_data tool must be used
6. Do NOT assess data quality. If data is present or fetched successfully, consider it satisfactory.
7. If the query is an analysis query, it is already satisfactory if the output is an analysis.

EXCEPTIONS:
1. If the query is a fetch reddit post query AND no reddit posts are found for the ticker AND there is no connection error, treat it as satisfactory

Determine if the output is satisfactory and provide a brief reason.
"""

        try:
            # Use the centralized reflection agent
            result = await self.reflection_agent.run(prompt, output_type=ReflectionResult)
            
            reflection = result.output
            logger.info(f"Reflection: {reflection.is_satisfactory} - {reflection.reason}")
            
            return reflection.is_satisfactory
            
        except Exception as e:
            logger.error(f"Error in reflection: {e}", exc_info=True)
            # On error, assume unsatisfactory to trigger retry
            return False

    async def analyze(self, query: str, context: AgentContext) -> Dict[str, Any]:
        """
        Single analysis step - processes one query with the agent
        
        Args:
            query: A single query string (e.g., "Fetch tweets..." or "Analyze probability...")
            context: The agent context containing fetched data and ml_context
            
        Returns:
            Dictionary with 'output' (the result) and 'tool' (the tool used, if any)
        """
        
        # Run the agent with the query and context
        result = await self.agent.run(query, deps=context)
        
        # Detect which tool was used and extract tool results from messages
        tool_used = None
        tool_results = []
        
        # Get all messages (this returns a list of messages)
        messages = result.all_messages()
        
        for msg in messages:
            if hasattr(msg, 'parts'):
                for part in msg.parts:
                    part_type = type(part).__name__
                    
                    # Extract tool name from ToolCallPart
                    if part_type == 'ToolCallPart' and hasattr(part, 'tool_name'):
                        tool_used = part.tool_name
                    
                    # Extract tool return data from ToolReturnPart
                    if part_type == 'ToolReturnPart':
                        if hasattr(part, 'tool_name') and hasattr(part, 'content'):
                            tool_results.append({
                                'tool': part.tool_name,
                                'result': part.content
                            })
        
        # Store MCP tool results in context intelligently
        if tool_results:
            for tool_result in tool_results:
                tool_name = tool_result['tool']
                tool_data = tool_result['result']
                
                # Skip if tool returned empty/None/error data
                if not tool_data or tool_data in [None, '', {}, []]:
                    continue
                
                # Skip discovery/schema tools - they're just for the agent's planning, not data
                discovery_tools = [
                    'list-databases', 'list-collections', 'collection-schema', 
                    'collection-indexes', 'pg_manage_schema', 'pg_get_setup_instructions'
                ]
                if tool_name in discovery_tools:
                    continue
                
                # Detect source based on tool name prefix (smarter than hardcoding specific tools)
                source = None
                if tool_name.startswith('pg_') or 'postgres' in tool_name.lower():
                    source = 'postgres'
                # elif tool_name in ['find', 'aggregate', 'count', 'collection-storage-size',
                #                    'db-stats', 'explain', 'mongodb-logs', 'export']:
                #     source = 'mongodb'
                else:
                    # Unknown tool - try to infer from data structure or use generic
                    logger.warning(f"Unknown MCP tool '{tool_name}', storing as generic data")
                    source = 'unknown'
                
                # Generate unique key for this data source
                data_key = f"{source}_{len([k for k in context.fetched_data if k.startswith(f'{source}_')])}"
                
                # Store with metadata
                stored_data = {
                    "query": query,
                    "tool": tool_name,
                    "data": tool_data,
                    "source": source
                }
                
                context.fetched_data[data_key] = stored_data
                context.queries_processed.append(query)
                
        # Return output and tool information
        return {
            "output": result.output,
            "tool": tool_used
        }
    
    async def run(self, queries: List[str], ml_context: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        """
        Main run loop for the sentiment agent.
        Processes a list of queries sequentially, maintaining context between queries.
        
        Args:
            queries: List of query strings to process in order
                    Examples:
                    - "Fetch tweets about NVDA from 2025-01-03 to 2025-01-10 from postgres"
                    - "Fetch reddit posts about NVDA from 2025-01-03 to 2025-01-10 from postgres"
                    - "Analyze the probability of NVDA going up in the next 7 days"
            ml_context: Optional context provided by orchestrator agent
                       This context is remembered across the entire plan
                       Example: "The ML model predicts 62% chance of NVDA going up in 7 days based on price data and technical indicators."
            **kwargs: Additional parameters (ticker can be provided explicitly if needed)
            
        Returns:
            Dictionary containing:
                - ml_context: The ML context provided by orchestrator (if any)
                - results: List of results for each query
                - final_analysis: The final analysis result (if last query was an analysis)
                - fetched_data_keys: Keys of all fetched data
        """
        
        # Initialize context for this run with ml_context
        context = AgentContext(ml_context=ml_context)
        
        # Store results for each query
        results = []
        
        # Retry configuration
        max_retries = 4
        
        # Use run_mcp_servers context manager to keep servers alive for entire session
        try:
            async with self.agent.run_mcp_servers():
                
                # Process each query sequentially
                for i, query in enumerate(queries, 1):
                    query_start = time.time()
                    logger.info(f"[SENTIMENT QUERY {i}/{len(queries)}]")
                    retry_count = 0
                    
                    while retry_count <= max_retries:
                        try:
                            attempt_start = time.time()
                            logger.info(f"[SENTIMENT QUERY {i}/{len(queries)}] Attempt {retry_count + 1}/{max_retries + 1} - Analyzing...")
                            
                            # Process the query with timeout (3 minutes per query)
                            result_data = await asyncio.wait_for(
                                self.analyze(query, context),
                                timeout=180
                            )
                            analyze_time = time.time() - attempt_start
                            logger.info(f"[SENTIMENT QUERY {i}/{len(queries)}] Analysis completed in {analyze_time:.2f}s")
                            
                            # Reflect on the result
                            reflect_start = time.time()
                            logger.info(f"[SENTIMENT QUERY {i}/{len(queries)}] Reflecting on result...")
                            is_satisfactory = await self.reflect(
                                query=query,
                                output=str(result_data["output"]),
                                tool_used=result_data["tool"]
                            )
                            reflect_time = time.time() - reflect_start
                            logger.info(f"[SENTIMENT QUERY {i}/{len(queries)}] Reflection completed in {reflect_time:.2f}s - Satisfactory: {is_satisfactory}")
                            
                            if is_satisfactory or retry_count == max_retries:
                                # Accept the result
                                query_time = time.time() - query_start
                                logger.info(f"[SENTIMENT QUERY {i}/{len(queries)}] ✓ Completed in {query_time:.2f}s total (after {retry_count} retries)")
                                results.append({
                                    "query": query,
                                    "result": str(result_data["output"]),
                                    "tool": result_data["tool"],
                                    "status": "success",
                                    "retries": retry_count
                                })
                                break
                            else:
                                # Retry
                                retry_count += 1
                                logger.warning(f"Query {i} unsatisfactory, retrying ({retry_count}/{max_retries})")
                                
                                # Exponential backoff before retrying
                                await self.exponential_backoff(retry_count - 1)
                        
                        except Exception as e:
                            logger.error(f"Error processing query {i} (attempt {retry_count + 1}): {e}", exc_info=True)
                            
                            if retry_count == max_retries:
                                # Max retries reached, record the error
                                results.append({
                                    "query": query,
                                    "error": str(e),
                                    "tool": None,
                                    "status": "error",
                                    "retries": retry_count
                                })
                                break
                            else:
                                # Retry
                                retry_count += 1
                                logger.warning(f"Retrying query {i} due to error ({retry_count}/{max_retries})")
                                # Exponential backoff before retrying
                                await self.exponential_backoff(retry_count - 1)
                        
        except* anyio.BrokenResourceError:
            # Suppress BrokenResourceError during MCP server cleanup - this is a known issue
            # The error occurs after queries have completed successfully
            pass
        
        # Prepare final response with actual fetched data for debugging
        # Input of CIO agent
        final_response = {
            "ml_context": ml_context,
            "total_queries": len(queries),
            "results": results,
            "fetched_data_keys": list(context.fetched_data.keys()),
            "queries_processed": context.queries_processed,
        }        

        # If the last query used analyze_data, extract the full SentimentAnalysisResponse from context
        if results and results[-1]["status"] == "success" and results[-1]["tool"] == "analyze_data":
            # Get the structured result directly from context instead of parsing messages
            final_response["final_analysis"] = context.last_analysis_result
        
        logger.info(f"Sentiment agent completed")
        
        return final_response


# ============================================================================
# Factory Function
# ============================================================================

def create_sentiment_agent(
    postgres_uri: Optional[str] = None,
    model_name: str = "gemini-2.5-flash-lite-preview-09-2025"
) -> SentimentAgent:
    """
    Factory function to create a SentimentAgent instance
    
    Args:
        postgres_uri: PostgreSQL connection URI (optional)
        model_name: Gemini model name (default: gemini-2.5-flash)
        
    Returns:
        SentimentAgent instance ready to process queries
    """
    config = AgentConfig(
        name="SentimentAgent",
        description="Analyzes social media sentiment using Gemini with sequential query processing",
        postgres_uri=postgres_uri,
        model_name=model_name
    )
    return SentimentAgent(config)
    