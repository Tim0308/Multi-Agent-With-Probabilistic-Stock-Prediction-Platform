import asyncio
import json
import sys
import os
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Add parent directory to path to import sentiment_agent
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from sentiment_agent import create_sentiment_agent


async def test_sentiment_agent():
    """Test sentiment agent with queries for sentiment analysis"""
    

    test_queries = [
        "Fetch tweets about AAPL from 2025-02-25 to 2025-03-11 from postgres",
        "Fetch reddit posts about AAPL from 2025-02-25 to 2025-03-11 from postgres",
        "Today is 2025-03-11, Analyze the probability of AAPL going up in the next 14 days"
    ]
    
    # Test with ML context from orchestrator
    mlcontext = "interpretation='\\nML Model Baseline Analysis for AAPL over 14 days:\\n\\nQUESTION: probability of return exceeding +0.0%\\nML PREDICTED PROBABILITY: 61.1%\\n\\nHow the probability was calculated:\\n- Predicted mean return: +2.08%\\n- Standard deviation: 7.38%\\n- Distribution: Normal(\u03bc=0.0208, \u03c3=0.0738)\\n\\nThe ML model predicts this based on 14d historical patterns from the 60-day lookback window.\\n\\n'"
    # Create agent
    agent = create_sentiment_agent(model_name="gemini-2.5-flash")
    
    # Run agent with queries
    result = await agent.run(queries=test_queries, ml_context=mlcontext)
    
    # Print results
    print("=" * 80)
    print("SENTIMENT AGENT TEST RESULTS")
    print("=" * 80)
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(test_sentiment_agent())