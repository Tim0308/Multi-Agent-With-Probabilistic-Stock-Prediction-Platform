import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from db.connection import init_db, close_db
from api.data_routes import router as data_router
from api.sentiment_routes import router as sentiment_router
from api.agent_routes import router  as agent_router
from api.ml_routes import router as ml_router

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)

# Suppress verbose logs from third-party libraries
logging.getLogger("google_genai.models").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db()
    logger.info("✅ Databases connected!")
    yield
    # Shutdown
    await close_db()
    logger.info("❌ Databases closed")

app = FastAPI(lifespan=lifespan)

# Configure CORS
allowed_origins = [
    "http://localhost:5173",  # Vite default dev server
    "http://localhost:5174",  # Vite alternative port
    "http://localhost:3000",  # Common React dev port
    "http://localhost:80",    # Docker frontend
]

# Add production frontend URL from environment
frontend_url = os.getenv("FRONTEND_URL")
if frontend_url:
    allowed_origins.append(frontend_url)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],  # Allow all methods (GET, POST, etc.)
    allow_headers=["*"],  # Allow all headers
)

# Register routers
app.include_router(data_router)
app.include_router(sentiment_router)
app.include_router(agent_router)
app.include_router(ml_router)  

@app.get("/ping")
async def ping():
    return {"status": "ok", "message": "pong"}

