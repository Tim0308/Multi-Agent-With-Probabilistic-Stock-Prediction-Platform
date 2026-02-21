import asyncio
import json
import sys
import os
import logging

# Configure logging
# logging.basicConfig(
#     level=logging.INFO,
#     format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
# )

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from orchestrator import create_orchestrator_agent


async def test_orchestrator():
    """Test orchestrator agent with a user query"""
    
    # Test user query
    user_query = "Today is 2023-06-12. whats the prob that TSM will go up in the next 30 days"
    
    print("=" * 80)
    print("ORCHESTRATOR AGENT TEST")
    print("=" * 80)
    print(f"User Query: {user_query}")
    print("=" * 80)
    print()
    
    # Create orchestrator agent
    orchestrator = create_orchestrator_agent(model_name="gemini-2.5-flash")
    
    # Run orchestrator
    result = await orchestrator.run(user_query)
    
    # Print results
    print("=" * 80)
    print("ORCHESTRATOR RESULTS")
    print("=" * 80)
    print(json.dumps(result, indent=2, default=str))
    print()
    
    # Print summary
    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)
    # print(result)
    print()
    
    if result.get('fundamental_plans', {}).get('queries'):
        print("Fundamental Agent Queries:")
        for i, query in enumerate(result['fundamental_plans']['queries'], 1):
            print(f"  {i}. {query}")
        print()
    
    if result.get('sentiment_plans', {}).get('queries'):
        print("Sentiment Agent Queries:")
        for i, query in enumerate(result['sentiment_plans']['queries'], 1):
            print(f"  {i}. {query}")
        print()


if __name__ == "__main__":
    asyncio.run(test_orchestrator())
