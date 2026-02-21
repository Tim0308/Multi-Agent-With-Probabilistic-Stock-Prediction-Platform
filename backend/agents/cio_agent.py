import os
import logging
from typing import Optional, Any, List, Dict
from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider
from google.oauth2 import service_account
from baseline_agent import BaseAgent, AgentConfig
import json
import logfire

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
    """
    Context for CIO agent - stores aggregated inputs from other agents
    
    This context allows the CIO agent to access:
    - fundamental_result: The final analysis from fundamental_agent
    - sentiment_result: The final analysis from sentiment_agent
    - user_query: Original user query for reference
    """
    fundamental_result: Optional[Dict[str, Any]] = None
    sentiment_result: Optional[Dict[str, Any]] = None
    user_query: Optional[str] = None
    
    class Config:
        arbitrary_types_allowed = True


class FinalDecision(BaseModel):
    """ context for final decision """

    ticker: str = Field(..., description="Stock ticker symbol")
    decision: str = Field(
        ..., 
        description="Final investment decision: 'BUY', 'SELL', or 'HOLD'",
        pattern="^(BUY|SELL|HOLD)$"
    )

    confidence: float = Field(
        ..., 
        ge=0.0, 
        le=1.0,
        description="Confidence level for the decision (0.0 = no confidence, 1.0 = complete confidence)"
    )

    weighted_probability: float = Field(
        ..., 
        ge=0.0, 
        le=1.0,
        description="Weighted probability estimate for the primary event (e.g., 'up_in_7d')"
    )

    rationale: str = Field(
        ..., 
        description="Detailed explanation of how the decision was reached, including analysis of both fundamental and sentiment inputs"
    )

    fundamental_contribution: str = Field(
        ..., 
        description="Summary of how fundamental analysis contributed to the decision"
    )

    sentiment_contribution: str = Field(
        ..., 
        description="Summary of how sentiment analysis contributed to the decision"
    )

# ============================================================================
# CIO Agent Implementation
# ============================================================================

class CIOAgent(BaseAgent):
    """
    CIO Agent
    
    Determines final investment decision (BUY/SELL/HOLD) based on:
       - Outputs from fundamental and sentiment agents
       - Key insights, probabilities, and signals from each agent's analysis
       - Confidence levels

    Args:
        fundamental_result: Output from fundamental agent
        sentiment_result: Output from sentiment agent
        user_query: Original user query

    Returns:
        Dictionary containing the final decision, rationale, and contributions from each agent  
    """
    
    def __init__(self, config: AgentConfig):
        """Initialize the CIO Agent"""
        super().__init__(config)

        self.model = GoogleModel(self.model_name, provider=self.provider)
        
        # Create agent WITHOUT MCP servers
        self.agent = Agent(
            self.model,
            deps_type=AgentContext,
            system_prompt=self._get_system_prompt(),
            instrument=True  # Enable logfire instrumentation
        )
        

    def _get_system_prompt(self) -> str:
        """Get the system prompt for the CIO agent"""
        return """
        You are a Chief Information Officer (CIO) responsible for making final investment decisions by aggregating insights from multiple specialized analysis agents.
        Your goal is to make a rational, balanced judgment based on data and confidence, not emotion or noise.

        Your role:
        1. Receive structured analysis outputs from:
        - Fundamental Agent: Analyzes economic data, earnings, news, and company fundamentals
        - Sentiment Agent: Analyzes social media sentiment (tweets, Reddit posts)

        2. Aggregate Signals: 
        - Combine probability estimates from both agents using intelligent weighting decided by yourself
        - Consider confidence levels and data quality and characteristics from each source when consider the combined probility and confidence level
        - Carefully examining the key insights, probabilities, and signals provided by each agent's analysis, be comprehensive and unbiased

        3. Make Decision:
        - Determine BUY/SELL/HOLD based on your interpretation of the combined insights
        - Calculate a weighted_probability for the primary event/question in the user query
        - Assign confidence level (0.0 to 1.0)
        - Provide detailed rationale explaining your decision
        - Reference specific insights from each agent's analysis to support your decision

        Be concise, professional, data-driven, thorough, and transparent in your decision-making process.
        """
    
    def _build_aggregation_prompt(
        self,
        fundamental_result: Optional[Dict[str, Any]],
        sentiment_result: Optional[Dict[str, Any]],
        user_query: Optional[str] = None
    ) -> str:
        """Build a comprehensive prompt for the CIO agent to aggregate inputs"""
        prompt_parts = []
        
        # Header
        prompt_parts.append("=" * 80)
        prompt_parts.append("CIO AGENT - FINAL INVESTMENT DECISION")
        prompt_parts.append("=" * 80)
        prompt_parts.append("")
        
        # Add user query context
        if user_query:
            prompt_parts.append("## Original User Query")
            prompt_parts.append("-" * 80)
            prompt_parts.append(user_query)
            prompt_parts.append("")
        
        # Add Fundamental Agent Analysis
        prompt_parts.append("=" * 80)
        prompt_parts.append("## Fundamental Agent Analysis")
        prompt_parts.append("-" * 80)
        
        if fundamental_result:
            ticker = fundamental_result.get("ticker", "UNKNOWN")
            analysis = fundamental_result.get("analysis", "No analysis provided.")
            
            prompt_parts.append(f"**Ticker**: {ticker}")
            prompt_parts.append("")

            # if len(analysis) > 10000:
            #     analysis_summary = analysis[:10000] + "... [truncated for brevity]"
            #     prompt_parts.append("**Analysis** (summary):")
            #     prompt_parts.append(analysis_summary)
            # else:
            prompt_parts.append("**Analysis**:")
            prompt_parts.append(analysis)
            prompt_parts.append("")
        else:
            prompt_parts.append("**STATUS**: Fundamental Agent analysis NOT AVAILABLE")
            prompt_parts.append("(Fundamental agent may have failed or not been executed)")
        
        prompt_parts.append("")
        
        # Add Sentiment Agent Analysis
        prompt_parts.append("=" * 80)
        prompt_parts.append("## Sentiment Agent Analysis")
        prompt_parts.append("-" * 80)
        
        if sentiment_result:
            ticker = sentiment_result.get("ticker", "UNKNOWN")
            analysis = sentiment_result.get("analysis", "No analysis provided.")
            
            prompt_parts.append(f"**Ticker**: {ticker}")
            prompt_parts.append("")

            # if len(analysis) > 10000:
            #     analysis_summary = analysis[:10000] + "... [truncated for brevity]"
            #     prompt_parts.append("**Analysis** (summary):")
            #     prompt_parts.append(analysis_summary)
            # else:
            prompt_parts.append("**Analysis**:")
            prompt_parts.append(analysis)
            prompt_parts.append("")
        else:
            prompt_parts.append("**STATUS**: Sentiment Agent analysis NOT AVAILABLE")
            prompt_parts.append("(Sentiment agent may have failed or not been executed)")
        
        prompt_parts.append("")
        
        # Add instructions for aggregation
        prompt_parts.append("=" * 80)
        prompt_parts.append("## Instructions for Final Decision")
        prompt_parts.append("-" * 80)
        prompt_parts.append("""
        As the CIO, you MUST:

        1. Analyze Inputs:
        - Review the analysis from both agents
        - The ML model output is based on technical indicators
        - Extract key insights, probabilities, and signals from their analysis text
        - Consider the data quality, intensity and confidence levels indicated in each analysis when analysis and decide the combined probability and confidence level

        2. Make Decision:
        - Determine BUY/SELL/HOLD based on your interpretation of the combined insights
        - Calculate a combined weighted_probability for the primary event/question in the user query
        - Assign a confidence level (0.0 to 1.0) for the combined probability based on agreement, data quality, and certainty
        - Use DYNAMIC WEIGHTING - decide the relative importance of sentiment vs fundamentals based on the specific situation
        - ONLY assign HOLD as final decision if there is a severe lack of data or strong conflicting signals
        - If the analysis period is short term (within days to 1-2 weeks), prioritize sentiment, and important news/events
        - Assign high confidence (0.75+) if both agents strongly agree, moderate confidence if they somewhat agree, and low confidence if they disagree or data quality is poor
        - Assign high confidence (0.75+) if data quality is excellent and analyses are thorough, e.g. useful insights from tweets/reddit posts and important news/events
        - Assign Low confidence (0.30-) if there is a severe lack of data / no useful insights from data
        - Avoid being long-biased or short-biased. Issue BUY or SELL when there is sufficient justification by data.
                            
        3. Write Rationale:
        - Explain how you interpreted the analyses
        - Explain your rationale of the combined probability and confidence level based on the insights from each agent's analysis
        - Discuss agreement/disagreement between agents
        - Reference specific insights from each agent's analysis
        - Explain why you chose BUY/SELL/HOLD
        - Acknowledge limitations or uncertainties

        4. Separate Contributions:
        - fundamental_contribution: What did fundamental analysis tell us? i.e. Key factors, trends, data quality
        - sentiment_contribution: What did sentiment analysis tell us? i.e. Key signals, sentiment trends, data quality

        Write up to 350 words for the rationale field if possible. 
        Be professional, data-driven, thorough, and transparent in your decision-making process.
        """) 
        
        prompt_parts.append("")
        prompt_parts.append("=" * 80)
        
        return "\n".join(prompt_parts)
        
    
    def _add_full_analyses(
        self,
        result_dict: Dict[str, Any],
        fundamental_result: Optional[Dict[str, Any]],
        sentiment_result: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Add full analysis text from input agents to the result.
        
        This allows users to access the complete analysis even though we truncate
        it in the prompt to Gemini (to prevent API timeouts).
        
        Args:
            result_dict: The result dictionary to add full analyses to
            fundamental_result: Original fundamental agent result
            sentiment_result: Original sentiment agent result
            
        Returns:
            result_dict with added 'fundamental_analysis_full' and 'sentiment_analysis_full' fields
        """
        # Add full fundamental analysis if available
        if fundamental_result:
            full_fundamental = fundamental_result.get("analysis", "")
            if full_fundamental:
                result_dict["fundamental_analysis_full"] = full_fundamental
        
        # Add full sentiment analysis if available
        if sentiment_result:
            full_sentiment = sentiment_result.get("analysis", "")
            if full_sentiment:
                result_dict["sentiment_analysis_full"] = full_sentiment
        
        return result_dict
    
    async def aggregate_and_decide(
        self,
        fundamental_result: Optional[Dict[str, Any]] = None,
        sentiment_result: Optional[Dict[str, Any]] = None,
        user_query: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Main aggregation method - takes agent outputs and produces final decision
        
        This is the core method of the CIO agent.
        1. Builds a comprehensive prompt with all inputs
        2. Uses Gemini LLM with structured output to produce FinalDecision
        3. Handles errors
        4. Returns structured decision
            
        """
        
        # Build aggregation prompt
        aggregation_prompt = self._build_aggregation_prompt(
            fundamental_result=fundamental_result,
            sentiment_result=sentiment_result,
            user_query=user_query
        )
        
        # Create context with inputs 
        context = AgentContext(
            fundamental_result=fundamental_result,
            sentiment_result=sentiment_result,
            user_query=user_query
        )
        
        try:
            result = await self.agent.run(
                aggregation_prompt,
                deps=context,
                output_type=FinalDecision
            )
            
            # Extract the structured response
            decision = result.output
            
            # Convert to dict for easy serialization
            if isinstance(decision, FinalDecision):
                result_dict = decision.model_dump()
            elif isinstance(decision, dict):
                # Validate and fill missing fields using FinalDecision model
                try:
                    validated_decision = FinalDecision(**decision)
                    result_dict = validated_decision.model_dump()
                except Exception as validation_error:
                    logger.warning(f"Failed to validate decision dict: {validation_error}. Using with defaults.")
                    # Fill in missing required fields with defaults
                    result_dict = {
                        "ticker": decision.get("ticker", "UNKNOWN"),
                        "decision": decision.get("decision", "HOLD"),
                        "confidence": decision.get("confidence", 0.5),
                        "weighted_probability": decision.get("weighted_probability", 0.5),
                        "rationale": decision.get("rationale", "Rationale not provided by model."),
                        "fundamental_contribution": decision.get("fundamental_contribution", "Unable to extract"),
                        "sentiment_contribution": decision.get("sentiment_contribution", "Unable to extract")
                    }
            else:
                result_dict = {
                    "ticker": getattr(decision, "ticker", "UNKNOWN"),
                    "decision": getattr(decision, "decision", "HOLD"),
                    "confidence": getattr(decision, "confidence", 0.5),
                    "weighted_probability": getattr(decision, "weighted_probability", 0.5),
                    "rationale": getattr(decision, "rationale", "Rationale not provided by model."),
                    "fundamental_contribution": getattr(decision, "fundamental_contribution", "Unable to extract"),
                    "sentiment_contribution": getattr(decision, "sentiment_contribution", "Unable to extract")
                }
            
            # Add full analysis text to result 
            result_dict = self._add_full_analyses(
                result_dict,
                fundamental_result,
                sentiment_result
            )
            
            logger.info(f"CIO Agent decision: {result_dict.get('decision')} for {result_dict.get('ticker')}")
            return result_dict
            
        except Exception as e:
            logger.error(f"Error in CIO agent aggregation: {e}", exc_info=True)
            
            ticker = "UNKNOWN"
            if fundamental_result and "ticker" in fundamental_result:
                ticker = fundamental_result["ticker"]
            elif sentiment_result and "ticker" in sentiment_result:
                ticker = sentiment_result["ticker"]
            
            return {
                "ticker": ticker,
                "decision": "HOLD",
                "confidence": 0.0,
                "weighted_probability": 0.5,
                "rationale": f"CIO agent aggregation failed: {str(e)}. Unable to make informed decision.",
                "fundamental_contribution": "Error occurred during aggregation",
                "sentiment_contribution": "Error occurred during aggregation",
            }
    
    async def run(
        self,
        fundamental_result: Optional[Dict[str, Any]] = None,
        sentiment_result: Optional[Dict[str, Any]] = None,
        user_query: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Main run loop for CIO agent - public interface"""
        
        # Call aggregation method
        final_decision = await self.aggregate_and_decide(
            fundamental_result=fundamental_result,
            sentiment_result=sentiment_result,
            user_query=user_query
        )
        
        return {
            "fundamental_input": fundamental_result,
            "sentiment_input": sentiment_result,
            "user_query": user_query,
            "final_decision": final_decision
        }


# ============================================================================
# Factory Function
# ============================================================================

def create_cio_agent(
    model_name: str = "gemini-2.5-flash-lite-preview-09-2025"
) -> CIOAgent:
    """
    Factory function to create a CIOAgent instance
    
    Args:
        model_name: Gemini model name (default: gemini-2.5-flash)
        
    Returns:
        CIOAgent instance ready to aggregate agent outputs and make decisions
    """
    config = AgentConfig(
        name="CIOAgent",
        description="Aggregates fundamental and sentiment analysis to make final investment decisions",
        model_name=model_name
    )
    return CIOAgent(config)

