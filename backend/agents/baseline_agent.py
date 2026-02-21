from abc import ABC, abstractmethod
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field
import logging
import os
import asyncio
import random
from google.oauth2 import service_account
from pydantic_ai.providers.google import GoogleProvider
# setup logging for all agents
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


class AgentConfig(BaseModel):
    """Base config shared by all agents."""
    name: str
    description: Optional[str] = None
    model_name: Optional[str] = None 


class BaseAgent(ABC):
    """Abstract base class for all agents (Fundamental, Sentiment, etc.)."""

    def __init__(self, config: AgentConfig):
        self.config = config
        self.name = config.name
        self.postgres_uri = os.getenv("DATABASE_URL")
        self.mongo_uri = os.getenv("MONGODB_URL")
        self.model_name = config.model_name
        # Get service account path from environment
        self.service_account_path = os.getenv(
            "GOOGLE_APPLICATION_CREDENTIALS",
            "/app/credentials/gen-google.json"  
        )
        
        # Vertex AI configuration
        self.project_id = os.getenv("VERTEX_AI_PROJECT_ID", "gen-lang-client-0627836092")
        self.location = os.getenv("VERTEX_AI_LOCATION", "global")
        
        self.credentials = service_account.Credentials.from_service_account_file(
            self.service_account_path,
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )

        self.provider = GoogleProvider(
            credentials=self.credentials,
            project=self.project_id,
            location=self.location
        )
        logger.info(f"Initialized agent: {self.name}")

    # -------------------
    # RETRY LOGIC
    # -------------------
    async def exponential_backoff(
        self, 
        retry_count: int, 
        base_delay: float = 1.0,
        max_delay: float = 32.0,
        jitter: bool = True
    ) -> None:
        """
        Implement exponential backoff with optional jitter.
        
        Args:
            retry_count: Current retry attempt (0-indexed)
            base_delay: Base delay in seconds (default: 1.0)
            max_delay: Maximum delay in seconds (default: 32.0)
            jitter: Add random jitter to prevent thundering herd (default: True)
        
        Formula: delay = min(base_delay * 2^retry_count, max_delay)
        With jitter: delay = delay * random(0.5, 1.5)
        """
        # Calculate exponential delay: 1, 2, 4, 8, 16, 32...
        delay = min(base_delay * (2 ** retry_count), max_delay)
        
        # Add jitter to prevent all clients retrying at the same time
        if jitter:
            # Random multiplier between 0.5 and 1.5
            jitter_multiplier = 0.5 + random.random()
            delay = delay * jitter_multiplier
        
        logger.info(f"{self.name}: Waiting {delay:.2f}s before retry {retry_count + 1}")
        await asyncio.sleep(delay)



    # -------------------
    # MAIN EXECUTION ENTRY
    # -------------------
    @abstractmethod
    async def run(self, **kwargs) -> Any:
        """Main run loop for the agent (to be implemented by subclasses)."""
        pass
