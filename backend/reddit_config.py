import os
from dotenv import load_dotenv

load_dotenv()

# Reddit API Configuration
# SECURITY: No hardcoded credentials - all values must be set in .env file
REDDIT_CONFIG = {
    "client_id": os.getenv("REDDIT_CLIENT_ID"),
    "client_secret": os.getenv("REDDIT_CLIENT_SECRET"),
    "user_agent": os.getenv("REDDIT_USER_AGENT", "RedditFetcher/1.0"),
}

# Validate required configuration
def validate_reddit_config():
    """
    Validate Reddit API configuration
    
    Returns:
        bool: True if validation passes
        
    Raises:
        ValueError: If required fields are missing
    """
    required_fields = ["client_id", "client_secret"]
    missing_fields = [field for field in required_fields if not REDDIT_CONFIG.get(field)]
    
    if missing_fields:
        raise ValueError(f"Missing required Reddit configuration: {', '.join(missing_fields)}")
    
    return True
