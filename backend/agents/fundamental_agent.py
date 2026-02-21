import os
import logging
import warnings
import time
import asyncio
from typing import Optional, Any, List, Dict
from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.mcp import MCPServerStdio
from baseline_agent import BaseAgent, AgentConfig
import json
import logfire
import anyio
from datetime import datetime, timedelta
import re

# Suppress Pydantic AI warnings about additionalProperties in MCP tool schemas
warnings.filterwarnings('ignore', message='.*additionalProperties.*')
warnings.filterwarnings('ignore', message='.*Source of additionalProperties.*')
# Configure logfire for detailed MCP debugging
# If no token: logs to console with INFO level
# If token present: sends to Logfire cloud
# logfire.configure(
#     send_to_logfire='if-token-present',
#     console=logfire.ConsoleOptions(verbose=True) if not os.getenv('LOGFIRE_TOKEN') else None
# )
logfire.configure(
    send_to_logfire=False)


logger = logging.getLogger(__name__)

# ============================================================================
# Utility Functions
# ============================================================================

def extract_clean_data_from_mcp(mcp_response: Any) -> Any:
    """
    Extract clean data from MongoDB MCP server's security wrapper.
    
    MongoDB MCP wraps responses in security tags like:
    ["Query resulted in X documents", "<untrusted-user-data-*>[{...}]</untrusted-user-data-*>"]
    OR just a single string:
    "<untrusted-user-data-*>[{...}]</untrusted-user-data-*>"
    
    This function extracts just the actual data.
    
    Args:
        mcp_response: Raw response from MCP tool (list, dict, or string)
        
    Returns:
        Clean data without security wrappers (usually parsed JSON)
    """
    
    # If it's a string, try to extract JSON from it directly
    if isinstance(mcp_response, str):
        # Try to extract JSON between security tags or just find JSON array/object
        json_match = re.search(r'(\[{.*?}\]|\{.*?\})', mcp_response, re.DOTALL)
        if json_match:
            try:
                # Parse the JSON string to get actual data structure
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass
        # If no JSON found, return as-is (might be an error message)
        return mcp_response
    
    # If it's a list (typical MCP response format)
    if isinstance(mcp_response, list):
        # Look through all elements for one containing JSON data
        for item in mcp_response:
            item_str = str(item)
            # Try to extract JSON between security tags or just find JSON array/object
            json_match = re.search(r'(\[{.*?}\]|\{.*?\})', item_str, re.DOTALL)
            if json_match:
                try:
                    # Parse the JSON string to get actual data structure
                    return json.loads(json_match.group(1))
                except json.JSONDecodeError:
                    continue
        
        # If no JSON found, return the last non-empty element (usually has the data)
        for item in reversed(mcp_response):
            if item and str(item).strip():
                return item
    
    # If it's already clean data (dict/list), return as-is
    return mcp_response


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
    """Result from reflection on query satisfaction"""
    is_satisfactory: bool = Field(..., description="True if the output satisfactorily answers the query, False otherwise")
    reason: Optional[str] = Field(None, description="Brief explanation of why it is or isn't satisfactory")

# Output format
class FundamentalAnalysisResponse(BaseModel):
    """Response from fundamental analysis"""
    ticker: str
    analysis: str
    output: List[ProbabilityEvent] = Field(
        ..., 
        description="List of probability events with their estimates. Example: [{'event': 'up_in_1d', 'probability': 0.72}]"
    )
    # Note: sources_used is added manually after LLM response, not part of structured output



# ============================================================================
# Fundamental Agent Implementation
# ============================================================================

class FundamentalAgent(BaseAgent):
    """
    Agent for fundamental analysis of stocks using Gemini through Vertex AI
    """
    
    def __init__(self, config: AgentConfig):
        super().__init__(config)
        
        self.model = GoogleModel(self.model_name, provider=self.provider)
        
        # Create MCP servers (each agent gets its own instances)
        # Packages are pre-installed globally in Dockerfile, so no --yes flag needed
        self.postgres_mcp = MCPServerStdio(
            'npx',
            [
                '@henkey/postgres-mcp-server',
                '--connection-string',
                self.postgres_uri
            ],
            timeout=120
        )
        
        self.mongo_mcp = MCPServerStdio(
            'npx',
            [
                'mongodb-mcp-server',
                '--readOnly'
            ],
            env={
                'MDB_MCP_CONNECTION_STRING': self.mongo_uri
            },
            timeout=120
        )
        
        # Create main agent with MCP servers (for data fetching)
        self.agent = Agent(
            self.model,
            deps_type=AgentContext,
            system_prompt=self._get_system_prompt(),
            mcp_servers=[self.postgres_mcp, self.mongo_mcp],
            instrument=True  # Enable logfire instrumentation
        )
        
        # Register custom tools on main agent
        self.agent.tool(self.fetch_recent_earnings_transcript)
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
        """Get the system prompt for the agent"""
        return """
        You are a financial analyst specializing in fundamental analysis of stocks.
        
        You have access to tools to fetch data from databases and perform analysis.
        
        IMPORTANT DATABASE ACCESS:
        
        PostgreSQL (FRED economic data):
        1. First use pg_manage_schema tool with operation "get_info" to inspect available tables
        2. Look for tables that match the data type requested (e.g., fred_daily, fred_monthly, fred_quarterly, etc.)
        3. Then use pg_execute_query tool with operation "select" to fetch the data using a SQL query
        4. DO NOT ask the user for table names - discover them yourself using pg_manage_schema
        
        MongoDB (News, earnings related data):
        1. First use list-collections and collection-schema to see available collections and collection scheme in a database
        2. Common collections: news, earnings, income_stmt
        3. Then use find to query documents with filters, or aggregate for complex queries
        4. DO NOT ask the user for collection or database names - discover them yourself
        
        MongoDB News collection schema:
        1. For date filtering in news collection, use "published_utc" field, published_utc is stored as string. Not date type
        2. For ticker filtering, use "ticker" field

        MongoDB Earnings, income statement collections:
        1. You must use collection-schema tool to inspect the collections before querying
        2. For date filtering in earnings related collections, use "reportedDate" field, reportedDate is stored as string.
        3. There are "annualEarnings" and "quarterlyEarnings" fields for earnings
        4. There are "annualReports" and "quarterlyReports" fields for income statements
        5. For fetching earnings, prevent data leakage by checking if the reportTime is "pre-market" or "post-market" relative to the query date. "pre-market" earnings can be fetched on the same day, "post-market" earnings can only be fetched on the next day or later.
        6. For ticker filtering, the key for ticker is "symbol", not "ticker"

        MongoDB Earnings Call Transcripts:
        1. You must use collection-schema tool to inspect the collections before querying
        2. Transcripts are stored in the earnings_call collection
        3. The quarter field follows the company's fiscal year definition (e.g., Q1, Q2, Q3, Q4)
        4. Use the fetch_recent_earnings_transcript tool to automatically check and fetch transcripts
        5. The tool handles all MongoDB queries internally 
        6. For ticker filtering, the key for ticker is "symbol", not "ticker"


        Tool usage rules:
        - If query says "Fetch... from postgres" → MUST use pg_manage_schema first, then pg_execute_query
        - If query says "Fetch... from mongo" → MUST use list-collections first, then find or aggregate
        - If query says "Analyze..." → use analyze_data tool with previously fetched data
        - If the query mentions fetching earnings call transcripts. Use fetch_recent_earnings_transcript tool
        - Do NOT fetch data when the query is an analysis request, just do the analysis using analyze_data tool
        - Be proactive - use the tools to discover schema/collections and fetch data without asking for clarification
        - DO NOT call fetch_recent_earnings_transcript tool when the query asks for quarterly earnings ONLY
        

        Final reminder:
        - You MUST use a tool, do not fabricate data or answer without using the tools
        - Database name for both postgres and mongo is called "project_dev"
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
        Build a comprehensive analysis prompt with all available context.
        Formats all fetched data nicely for Gemini's large context window.
        
        Args:
            analysis_query: The analysis question to answer
            fetched_data: All data fetched from databases
            ml_context: Optional context from orchestrator agent
            
        Returns:
            Formatted prompt string for analysis with all data included
        """
        prompt_parts = []
        
        # Header
        prompt_parts.append("=" * 80)
        prompt_parts.append("FUNDAMENTAL ANALYSIS REQUEST")
        prompt_parts.append("=" * 80)
        prompt_parts.append("")
        
        # Add ML context from orchestrator if provided
        if ml_context:
            prompt_parts.append("## Context from Orchestrator Agent")
            prompt_parts.append("-" * 80)
            prompt_parts.append(ml_context)
            prompt_parts.append("")
        
        # Add all fetched data - just dump as plain strings, LLM will understand
        prompt_parts.append("## Fetched Data")
        prompt_parts.append("-" * 80)
        
        if not fetched_data:
            prompt_parts.append("No data available.")
            prompt_parts.append("")
        else:
            for data_key, data_value in fetched_data.items():
                prompt_parts.append(f"\n### Data Source: {data_key}")
                prompt_parts.append("")
                
                # Just convert everything to string and dump it
                # LLM is smart enough to understand any format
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
        prompt_parts.append("## Instructions")
        prompt_parts.append("-" * 80)
        prompt_parts.append("""
You are a professional fundamental financial analyst.

**IF NO DATA IS AVAILABLE:**
- Analysis field: State "No data available for analysis."
- Output field: Provide a BLIND GUESS using 0.5 (50%) for all probability events to indicate maximum uncertainty
- Do not fabricate data points

**IF DATA IS AVAILABLE:**
1. **Analyze Thoroughly:**
   - Review all fetched data from every source (PostgreSQL and MongoDB)
   - PostgreSQL data: Economic indicators, market data, price/volume data
   - MongoDB data: News sentiment, social media trends, text analysis
   - Consider the ML context from the orchestrator (if provided)
   - Look for patterns, trends, and correlations across all data sources
   - Identify key factors that impact the analysis query
   - Consider timeframes, data recency, and relevance to the query, do not think in the long term when the query asks for a short term analysis, e.g. 1 day, 7 days

2. **Provide Specific Insights:**
   - Prioritize the most recent news and data relevant to the analysis date
   - Reference specific data points from the fetched data (both numeric and textual)
   - For numeric data: cite specific values, trends, and changes
   - For text data: analyze sentiment, key themes, and market narratives
   - For news data, do NOT be swayed by titles and irrelevant articles. Important news and articles should focus on real breakthroughs, new deals, government support, mergers/acquisitions, scandals, lawsuits, major product launches, leadership changes, etc. Your focus should be on how impactful the content of the news is, NOT sentiment.
   - For news and articles, IGNORE those with clickbait titles or irrelevant content that is not related to the company's recent activites or fundamentals, like ""Nvidia's Stock Hasn't Been This Cheap in Nearly a Year", ""300 Billion Reasons to Buy Nvidia Stock Like There's No Tomorrow", etc.
   - If earnings call transcript is not available, do NOT consider earnings data and income statements AT ALL
   - For short term analysis (within days or 1 to 2 weeks), consider FRED daily data more for macroeconomic trends
   - For current dates close to earnings release, consider the earnings call transcript if available
   - Explain the reasoning behind your conclusions
   - Consider both positive and negative factors
   - Discuss any limitations or missing data
   - Explain the adjustments made based on the ML context (if any), i.e. Why you adjusted probabilities up or down
   - Refrain from adjusting probabilities too drastically (30%+) without overwhelmingly strong data support and strong confidence in your analysis. E.g. only adjust drastically (30%+) if there is huge breakthroughs like government support, major new deals, huge scandals, etc. ALONG WITH strong market sentiment. i.e. extremely strong bullish/bearish outlook in all aspects.
   - Do NOT over-react to old news or fundamentals that are already well known, focus on new information that impacts short term outlook if the analysis is short term.        
   - Your focus is to analyze how recent fundamentals and news impact short term stock movement, not sentiment deduced from news titles and biased articles.      
                                                            
3. **Quantify Your Assessment (REQUIRED):**
   - Identify the key probability events from the analysis query
   - Provide probability estimates (0-1 scale) for EACH event
   - Use descriptive keys like: 'up_in_1d', 'up_5%_in_1d'
   - Explain the confidence level for each probability

**Structure Your Response (ALWAYS):**
You MUST return a response with these exact fields:
- ticker: The stock ticker symbol
- analysis: Text analysis (or "No data available for analysis." if no data), do NOT output more than 250 words
- output: List of probability events, where each event has:
  - event: string describing the event (e.g., "up_in_1d", "up_5%_in_7d")
  - probability: float between 0 and 1

Example output structure:
{
    "ticker": "NVDA",
    "analysis": "Executive Summary: Based on analysis... [detailed text]",
    "output": [
        {"event": "up_in_1d", "probability": 0.68},
        {"event": "up_2%_in_1d", "probability": 0.45},
        {"event": "up_2%_in_7d", "probability": 0.72}
    ]
}

Write up to 350 words for the analysis field if possible.      
Be data-driven, professional, and comprehensive in your analysis.
""")
        
        prompt_parts.append("=" * 80)
        prompt_parts.append("")
        
        return "\n".join(prompt_parts)
    
    
    async def fetch_recent_earnings_transcript(
        self, 
        ctx: RunContext[AgentContext], 
        ticker: str, 
        current_date: str
    ) -> str:
        """
        Fetch earnings call transcript
        
        This tool assumes earnings data has already been fetched and is available in context.
        It will:
        1. Look through the fetched_data in context to find earnings information
        2. Check if current_date is within 2 days after the most recent reportedDate
        3. If yes, extract the fiscal quarter and fetch the transcript from earnings_call collection
        
        The quarter format follows the company's fiscal year definition from the earnings data.
        
        Args:
            ctx: Agent context (should already contain earnings data)
            ticker: Stock ticker symbol (e.g., 'NVDA', 'AAPL')
            current_date: Current date in YYYY-MM-DD format (from user query)
            
        Returns:
            String message about what was fetched or why nothing was fetched
        """
        
        try:
            logger.info(f"Checking for recent earnings transcript: {ticker} on {current_date}")
            
            # Extract earnings data from context and include it directly in the prompt
            earnings_data_str = "No earnings data found in context."
            for key, value in ctx.deps.fetched_data.items():
                # Look for data that contains earnings info or mentions the ticker
                value_str = str(value)
                if 'reportedeps' in value_str.lower() and 'reporteddate' in value_str.lower():
                    earnings_data_str = f"Earnings data from {key}:\n{value_str}\n"
                    break  # Found earnings data, use it
            
            check_and_fetch_prompt = f"""
            Here is the earnings data already in context:
            {earnings_data_str}
            
            If the most recent reportedDate is NOT within 2 days before {current_date}, Do NOT fetch the transcript and return: "No recent earnings report for {ticker} within 2 days before {current_date} due to system design."
            
            If it IS within 2 days, proceed to fetch the transcript:
            1. Identify the most recent earnings report's reportedDate and fiscalDateEnding.
            2. Map the reportedDate or fiscalDateEnding to the fiscal quarter (e.g. YYYYQ1, YYYYQ2, YYYYQ3, YYYYQ4, where YYYY is the year). Most companies Q1 ends in April / May, i.e. earnings reported in April or May would be Q1 earnings.
            3. Use MongoDB tools to check the earnings_call collection info and query the collection with the symbol being {ticker} and the identified fiscal quarter to fetch the transcript.
            
            Important: 
            - Determine which quarter corresponds to the most recent earnings report based on the company's fiscal year definition
            - Extract the exact quarter from the earnings data already in context
            - If no earnings data is found in context, return: "No earnings data in context for {ticker}"
            """
            
            # Create a temporary agent WITHOUT custom tools to prevent infinite recursion
            # Only has MCP tools (MongoDB/PostgreSQL) for data fetching
            temp_agent = Agent(
                self.model,
                deps_type=AgentContext,
                system_prompt=self._get_system_prompt(),
                mcp_servers=[self.mongo_mcp],
                instrument=True
            )
            
            transcript_result = await temp_agent.run(
                check_and_fetch_prompt,
                deps=ctx.deps
            )
            
            result_message = transcript_result.output 
            logger.info(f"Transcript fetch result: {result_message}")
            
            return result_message
            
        except Exception as e:
            logger.error(f"Error in fetch_recent_earnings_transcript: {e}", exc_info=True)
            error_msg = f"Error fetching earnings transcript for {ticker}: {str(e)}"
            return error_msg
    
    
    async def analyze_data(self, ctx: RunContext[AgentContext], analysis_query: str) -> Dict[str, Any]:
        """
        Analyze the data that has been fetched and stored in context.
        Returns structured analysis with probability estimates.
        
        Args:
            ctx: The agent context containing all fetched data
            analysis_query: The analysis question to answer
            
        Returns:
            Dictionary with ticker, analysis, and output probabilities
        """
        
        # Get all fetched data from context
        all_data = ctx.deps.fetched_data
        
        # Count sources used
        sources_count = {}
        if all_data:
            # Count by source type
            for item in all_data:
                # Check if item is a dict before accessing .get()
                if isinstance(item, dict):
                    source = item.get("source", "unknown")
                    sources_count[source] = sources_count.get(source, 0) + 1
        
        logger.info(f"Sources used in fundamental analysis: {sources_count}")
        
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
            logger.warning("Running analysis with no fetched data (blind guess mode)")

        # Use the centralized analysis agent (no MCP servers)
        result = await self.analysis_agent.run(
            analysis_prompt, 
            deps=ctx.deps,
            output_type=FundamentalAnalysisResponse
        )
        
        # Extract the structured response from AgentRunResult.output
        response = result.output
        
        # Convert to dict and add sources_used
        if isinstance(response, FundamentalAnalysisResponse):
            result_dict = response.model_dump()
        elif isinstance(response, dict):
            result_dict = response
        else:
            # Fallback - try to convert to dict
            result_dict = {"ticker": "UNKNOWN", "analysis": str(response), "output": []}
        
        # Add sources count to result
        result_dict["sources_used"] = sources_count if sources_count else None
        
        # Store result in context for easy retrieval
        ctx.deps.last_analysis_result = result_dict

        # Return as dict
        return result_dict

    async def analyze(self, query: str, context: AgentContext) -> Dict[str, Any]:
        """
        Single analysis step - processes one query with the agent
        
        Args:
            query: A single query string (e.g., "Fetch FRED data..." or "Analyze probability...")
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
                elif tool_name in ['find', 'aggregate', 'count', 'collection-storage-size',
                                   'db-stats', 'explain', 'mongodb-logs', 'export', 'fetch_recent_earnings_transcript']:
                    source = 'mongodb'
                else:
                    # Unknown tool - try to infer from data structure or use generic
                    logger.warning(f"Unknown MCP tool '{tool_name}', storing as generic data")
                    source = 'unknown'
                
                # Generate unique key for this data source
                data_key = f"{source}_{len([k for k in context.fetched_data if k.startswith(f'{source}_')])}"
                
                # Clean the data from MCP security wrappers before storing
                clean_data = extract_clean_data_from_mcp(tool_data)
                
                # Store with metadata
                stored_data = {
                    "query": query,
                    "tool": tool_name,
                    "data": clean_data,  # Store cleaned data instead of raw
                    "source": source
                }
                
                context.fetched_data[data_key] = stored_data
                context.queries_processed.append(query)
                
        # Return output and tool information
        return {
            "output": result.output,
            "tool": tool_used
        }
    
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
2. For data fetching queries, output should say data is successfully fetched or actual data is present in the output
3. If data is not fetched due to "system design". Treat it as satisfactory.
4. For fetch queries, a tool must be used used
5. If not specified as "system design", output should not contain phrases like "could not", "failed to", "unable to", "no data found"
6. For analysis queries (e.g. analyze the probability...), analyze_data tool must be used
7. Do NOT assess data quality. If data is present or fetched successfully, consider it satisfactory.
8. If the query is an analysis query, it is already satisfactory if the output is an analysis.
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


    async def run(self, queries: List[str], ml_context: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        """
        Main run loop for the fundamental agent.
        Processes a list of queries sequentially, maintaining context between queries.
        
        Args:
            queries: List of query strings to process in order
                    Examples:
                    - "Fetch FRED daily data from 2025-01-03 to 2025-01-10 from postgres"
                    - "Fetch FRED monthly data from 2024-12 to 2025-01 from postgres"
                    - "Analyze the probability of NVDA going up in the next 7 days"
            ml_context: Optional context provided by orchestrator agent
                       This context is remembered across the entire plan
                       Example: "The ML model predicts 62% change of NVDA going up in 7 days based on price data and technical indicators."
            **kwargs: Additional parameters (ticker can be provided explicitly if needed)
            
        Returns:
            Dictionary containing:
                - ml_context: The ML context provided by orchestrator
                - results: List of results for each query
                - final_analysis: The final analysis result (if last query was an analysis)
                - fetched_data_keys: Keys of all fetched data
        """
        
        # Initialize context for this run with ml_context
        context = AgentContext(ml_context=ml_context)
        
        # Store results for each query
        results = []
        
        # Configuration for retries
        max_retries = 4
        
        # Use run_mcp_servers context manager to keep servers alive for entire session
        try:
            async with self.agent.run_mcp_servers():
                
                # Process each query sequentially
                for i, query in enumerate(queries, 1):
                    query_start = time.time()
                    logger.info(f"[FUNDAMENTAL QUERY {i}/{len(queries)}]")
                    retry_count = 0
                    query_satisfied = False
                    
                    while retry_count <= max_retries and not query_satisfied:
                        try:
                            attempt_start = time.time()
                            logger.info(f"[FUNDAMENTAL QUERY {i}/{len(queries)}] Attempt {retry_count + 1}/{max_retries + 1} - Analyzing...")
                            
                            # Process the query with timeout (3 minutes per query)
                            result_data = await asyncio.wait_for(
                                self.analyze(query, context),
                                timeout=80
                            )
                            analyze_time = time.time() - attempt_start
                            logger.info(f"[FUNDAMENTAL QUERY {i}/{len(queries)}] Analysis completed in {analyze_time:.2f}s")
                            
                            # Reflect on the result to determine if it's satisfactory
                            reflect_start = time.time()
                            logger.info(f"[FUNDAMENTAL QUERY {i}/{len(queries)}] Reflecting on result...")
                            is_satisfactory = await self.reflect(
                                query=query,
                                output=str(result_data["output"]),
                                tool_used=result_data.get("tool")
                            )
                            reflect_time = time.time() - reflect_start
                            logger.info(f"[FUNDAMENTAL QUERY {i}/{len(queries)}] Reflection completed in {reflect_time:.2f}s - Satisfactory: {is_satisfactory}")
                            
                            if is_satisfactory:
                                # Success! Add to results and move on
                                query_satisfied = True
                                query_time = time.time() - query_start
                                logger.info(f"[FUNDAMENTAL QUERY {i}/{len(queries)}] ✓ Completed in {query_time:.2f}s total (after {retry_count} retries)")
                                results.append({
                                    "query": query,
                                    "result": str(result_data["output"]),
                                    "tool": result_data["tool"],
                                    "status": "success",
                                    "retry_count": retry_count
                                })
                                logger.info(f"Query {i} satisfied on attempt {retry_count + 1}")
                            else:
                                # Unsatisfactory result
                                if retry_count < max_retries:
                                    retry_count += 1
                                    logger.warning(f"Query {i} unsatisfactory. Retrying... ({retry_count}/{max_retries})")
                                    # Exponential backoff before retry
                                    await self.exponential_backoff(retry_count - 1)
                                else:
                                    # Max retries reached
                                    logger.error(f"Query {i} failed after {max_retries + 1} attempts")
                                    results.append({
                                        "query": query,
                                        "result": str(result_data["output"]),
                                        "tool": result_data["tool"],
                                        "status": "failed_reflection",
                                        "retry_count": retry_count
                                    })
                                    query_satisfied = True  # Stop retrying
                            
                        except Exception as e:
                            logger.error(f"Error processing query {i} (attempt {retry_count + 1}): {e}", exc_info=True)
                            
                            if retry_count < max_retries:
                                retry_count += 1
                                logger.warning(f"Retrying due to exception... ({retry_count}/{max_retries})")
                                # Exponential backoff before retry
                                await self.exponential_backoff(retry_count - 1)
                            else:
                                # Max retries reached
                                results.append({
                                    "query": query,
                                    "error": str(e),
                                    "tool": None,
                                    "status": "error",
                                    "retry_count": retry_count
                                })
                                query_satisfied = True  # Stop retrying
                        
        except* anyio.BrokenResourceError:
            # Suppress BrokenResourceError during MCP server cleanup - this is a known issue
            # The error occurs after queries have completed successfully
            pass
        
        # Prepare final response with actual fetched data for debugging
        final_response = {
            "ml_context": ml_context,
            "total_queries": len(queries),
            "results": results,
            "fetched_data_keys": list(context.fetched_data.keys()),
            "queries_processed": context.queries_processed,
            # "all_fetched_data": context.fetched_data
        }        

        # If the last query used analyze_data, extract the full FundamentalAnalysisResponse from context
        if results and results[-1]["status"] == "success" and results[-1]["tool"] == "analyze_data":
            # Get the structured result directly from context instead of parsing messages
            final_response["final_analysis"] = context.last_analysis_result
        
        logger.info(f"Fundamental agent completed")
        
        return final_response


# ============================================================================
# Factory Function
# ============================================================================

def create_fundamental_agent(
    postgres_uri: Optional[str] = None,
    mongo_uri: Optional[str] = None,
    model_name: str = "gemini-2.5-flash-lite-preview-09-2025"
) -> FundamentalAgent:
    """
    Factory function to create a FundamentalAgent instance
    
    Args:
        postgres_uri: PostgreSQL connection URI (optional)
        mongo_uri: MongoDB connection URI (optional)
        model_name: Gemini model name (default: gemini-2.5-flash-lite-preview-09-2025)
        
    Returns:
        FundamentalAgent instance ready to process queries
    """
    config = AgentConfig(
        name="FundamentalAgent",
        description="Analyzes company fundamentals using Gemini with sequential query processing",
        postgres_uri=postgres_uri,
        mongo_uri=mongo_uri,
        model_name=model_name
    )
    return FundamentalAgent(config)
