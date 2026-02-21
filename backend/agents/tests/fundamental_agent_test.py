import asyncio
import json
import sys
import os
import logging

# Configure logging to see logger.info messages
# logging.basicConfig(
#     level=logging.INFO,
#     format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
# )

# Add parent directory to path to import fundamental_agent
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from fundamental_agent import create_fundamental_agent


async def test_fundamental_agent():
    """Test fundamental agent with queries"""
    
    # # Test queries
    # test_queries = [
    #     "Fetch FRED daily data from 2025-03-13 to 2025-03-20 from postgres",
    #     "Fetch FRED monthly data from 2025-01 to 2025-03 from postgres",
    #     "Fetch news articles about NVDA from 2025-03-13 to 2025-03-20 from mongo",
    #     "Fetch the 2 most recent quarterly earnings for NVDA on or before 2025-03-20 from mongo",
    #     "Fetch the 2 most recent income statements for NVDA on or before 2025-03-20 from mongo",
    #     "Today is 2025-03-20, Analyze the probability of NVDA going up in the next 7 days"
    # ]

    # test_queries = [
    #     "Fetch FRED daily data from 2025-02-02 to 2025-02-16 from postgres",
    #     "Fetch FRED monthly data from 2024-12 to 2025-02 from postgres",
    #     "Fetch news articles about RDDT from 2025-02-02 to 2025-02-16from mongo",
    #     "Fetch the 2 most recent quarterly earnings for RDDT on or before 2025-02-16 from mongo",
    #     "Fetch the 2 most recent income statements for RDDT on or before 2025-02-16 from mongo",
    #     "Fetch the most recent earnings transcript for RDDT on or before 2025-02-16, use fetch_recent_earnings_transcript tool",
    #     "Today is 2025-02-16, Analyze the probability of RDDT going up in the next 7 days, use analyze_data tool"
    # ]

    test_queries = [
        "Fetch FRED daily data from 2025-02-26 to 2025-03-11 from postgres",
        "Fetch FRED monthly data from 2025-01 to 2025-03 from postgres",
        "Fetch news articles about AAPL from 2025-02-26 to 2025-03-11 from mongo",
        "Fetch the 2 most recent quarterly earnings for AAPL on or before 2025-03-11 from mongo",
        "Fetch the 2 most recent income statements for AAPL on or before 2025-03-11 from mongo",
        "Fetch the most recent earnings transcript for AAPL on or before 2025-03-11, use the fetch_recent_earnings_transcript tool",
        "Today is 2025-03-11, Analyze the probability of AAPL going up in the next 14 days, use the analyze_data tool"
    ]
    mlcontext = "interpretation='\\nML Model Baseline Analysis for AAPL over 14 days:\\n\\nQUESTION: probability of return exceeding +0.0%\\nML PREDICTED PROBABILITY: 61.1%\\n\\nHow the probability was calculated:\\n- Predicted mean return: +2.08%\\n- Standard deviation: 7.38%\\n- Distribution: Normal(\u03bc=0.0208, \u03c3=0.0738)\\n\\nThe ML model predicts this based on 14d historical patterns from the 60-day lookback window.\\n\\n'"
    # mlcontext = ""
    # Create agent
    agent = create_fundamental_agent(model_name="gemini-2.5-flash")
    
    # Run agent with queries
    result = await agent.run(queries=test_queries, ml_context=mlcontext)
    
    # Print results
    print("=" * 80)
    print("FUNDAMENTAL AGENT TEST RESULTS")
    print("=" * 80)
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(test_fundamental_agent())