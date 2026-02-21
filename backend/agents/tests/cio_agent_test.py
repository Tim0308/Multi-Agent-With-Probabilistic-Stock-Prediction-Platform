import asyncio
import json
import sys
import os
import logging
import time
# Add parent directory to path to import agents
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from fundamental_agent import create_fundamental_agent
from sentiment_agent import create_sentiment_agent
from cio_agent import create_cio_agent

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

async def test_cio_agent():
    """
    Test CIO agent with outputs from fundamental and sentiment agents
    """
    
    # Test queries
    test_queries_fundamental = [
        "Fetch FRED daily data from 2025-02-26 to 2025-03-11 from postgres",
        "Fetch FRED monthly data from 2025-01 to 2025-03 from postgres",
        "Fetch news articles about AAPL from 2025-02-26 to 2025-03-11 from mongo",
        "Fetch the 2 most recent quarterly earnings for AAPL on or before 2025-03-11 from mongo",
        "Fetch the 2 most recent income statements for AAPL on or before 2025-03-11 from mongo",
        "Fetch the most recent earnings transcript for AAPL on or before 2025-03-11, use the fetch_recent_earnings_transcript tool",
        "Today is 2025-03-11, Analyze the probability of AAPL going up in the next 14 days, use the analyze_data tool"
    ]

    test_queries_sentiment = [
        "Fetch tweets about AAPL from 2025-02-25 to 2025-03-11 from postgres",
        "Fetch reddit posts about AAPL from 2025-02-25 to 2025-03-11 from postgres",
        "Today is 2025-03-11, Analyze the probability of AAPL going up in the next 14 days"
    ]

    user_query = "Today is 2025-03-11, Analyze the probability of Apple going up in the next 14 days"

    mlcontext = "interpretation='\\nML Model Baseline Analysis for AAPL over 14 days:\\n\\nQUESTION: probability of return exceeding +0.0%\\nML PREDICTED PROBABILITY: 61.1%\\n\\nHow the probability was calculated:\\n- Predicted mean return: +2.08%\\n- Standard deviation: 7.38%\\n- Distribution: Normal(\u03bc=0.0208, \u03c3=0.0738)\\n\\nThe ML model predicts this based on 14d historical patterns from the 60-day lookback window.\\n\\n'"
    start_time = time.time()
    # Create fundamental agent
    fundamental_agent = create_fundamental_agent(model_name="gemini-2.5-flash")
    # Run agent with queries
    result = await fundamental_agent.run(queries=test_queries_fundamental, ml_context=mlcontext)
    fundamental_result = result["final_analysis"]

    # Create sentiment agent
    sentiment_agent = create_sentiment_agent(model_name="gemini-2.5-flash-lite")
    # Run agent with queries
    result = await sentiment_agent.run(queries=test_queries_sentiment, ml_context=mlcontext)
    sentiment_result = result["final_analysis"]


    # ============================================================================
    # Test the CIO Agent
    # ============================================================================
    
    print("=" * 80)
    print("CIO AGENT TEST WITH SAMPLE DATA")
    print("=" * 80)
    print("\nInput Summary:")
    print(f"  Fundamental Agent: {fundamental_result['ticker']} - {fundamental_result['output'][0]['event']} = {fundamental_result['output'][0]['probability']:.2f}")
    print(f"  Sentiment Agent: {sentiment_result['ticker']} - {sentiment_result['output'][0]['event']} = {sentiment_result['output'][0]['probability']:.2f}")
    print(f"  User Query: {user_query}")
    print("\n" + "=" * 80)
    print("Running CIO Agent...")
    print("=" * 80 + "\n")
 
    # Create CIO agent
    cio_agent = create_cio_agent(model_name="gemini-2.5-flash")
    
    # Run aggregation and decision
    result = await cio_agent.run(
        fundamental_result=fundamental_result,
        sentiment_result=sentiment_result,
        user_query=user_query
    )
    end_time = time.time()
    print(f"CIO Agent run time: {end_time - start_time:.2f} seconds")
    # Print full results (JSON format)
    print("\n" + "=" * 80)
    print("FULL CIO AGENT RESULTS (JSON)")
    print("=" * 80)
    print(json.dumps(result, indent=2, default=str))
    
    # Print formatted summary
    print("\n" + "=" * 80)
    print("DECISION SUMMARY")
    print("=" * 80)
    decision = result["final_decision"]
    print(f"\nTicker: {decision['ticker']}")
    print(f"Decision: {decision['decision']}")
    print(f"Weighted Probability: {decision['weighted_probability']:.2f} ({decision['weighted_probability']*100:.1f}%)")
    print(f"Confidence: {decision['confidence']:.2f} ({decision['confidence']*100:.1f}%)")
    
    print(f"\nRationale:")
    print("-" * 80)
    # Split rationale into paragraphs for better readability
    rationale_paragraphs = decision['rationale'].split('\n\n')
    for para in rationale_paragraphs:
        if para.strip():
            print(f"  {para.strip()}")
            print()
    
    print(f"\nFundamental Contribution:")
    print(f"  {decision['fundamental_contribution']}")
    
    print(f"\nSentiment Contribution:")
    print(f"  {decision['sentiment_contribution']}")
    
    print(f"\nTime Taken: {end_time - start_time:.2f} seconds")
    print("\n" + "=" * 80)


if __name__ == "__main__":
    asyncio.run(test_cio_agent())
