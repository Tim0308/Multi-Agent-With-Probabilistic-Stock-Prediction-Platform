# Multi-Agent Stock Prediction Platform

## Overview

This platform integrates machine learning, multi-agent systems, and real-time data to provide explainable stock market predictions. The system combines:

- **Probabilistic LSTM Model**: Multi-horizon (1d, 7d, 14d, 30d) forecasting with uncertainty quantification
- **Multi-Agent System**: Specialized AI agents for fundamental analysis, sentiment analysis, and CIO-level decision synthesis
- **Interactive Dashboard**: Real-time visualization of predictions, agent reasoning, and backtest performance
- **Comprehensive Data Pipeline**: Integration of OHLCV data, macroeconomic indicators (FRED), news articles, and social sentiment (Twitter/Reddit)

The platform outputs probability distributions rather than point estimates, enabling threshold-aligned queries like "probability of NVDA exceeding +5% in 7 days". All analysis includes structured rationales showing how fundamental, sentiment, and quantitative signals combine into final BUY/SELL/HOLD recommendations.

---

## Project Structure

```
comp4805/
├── backend/                 # FastAPI backend service
│   ├── agents/             # Multi-agent system (Orchestrator, Fundamental, Sentiment, CIO)
│   ├── api/                # REST API routes (agents, data, ML, sentiment)
│   ├── db/                 # Database schemas and connection management
│   ├── utils/              # Feature engineering, LSTM inference, data utilities
│   └── main.py             # FastAPI application entry point
│
├── frontend/               # React + TypeScript dashboard
│   ├── src/
│   │   ├── pages/         # UI pages (Playground, Agent Lab, ML Lab, History, Agent Flow)
│   │   ├── components/    # Reusable UI components and charts
│   │   ├── services/      # API client and state management
│   │   └── types/         # TypeScript type definitions
│   └── package.json
│
├── ml/                     # Machine learning training and experimentation
│   ├── lstm_training.py           # Baseline LSTM training
│   ├── lstm_training_purged.py   # Training with purged k-fold CV
│   ├── lstm_optuna_tuning.py     # Hyperparameter optimization
│   ├── lstm_inference.py          # Inference and probability computation
│   └── feature_engineering.py     # Feature pipeline (46 technical indicators)
│
├── collector/              # Scheduled data collection service
│   └── collect.py          # Daily data ingestion orchestrator
│
├── build/                  # Docker and deployment configuration
│   ├── docker-compose.dev.yml    # Development environment
│   ├── docker-compose.prod.yml   # Production environment
│   └── Dockerfile.*              # Container build definitions
│
└── docs/                   # Documentation
    ├── Methodology.md      # Experimental design and evaluation protocols
    ├── report_draft.md     # System design and construction report
    ├── Appendix.md         # Technical appendices (schemas, APIs, dependencies)
    └── STRATEGY_DOCUMENTATION.md  # Backtesting strategy and metrics
```

---

## Development Setup

### Prerequisites

- Docker >= 24.0
- Docker Compose >= 2.20

### Clone the project

```
git clone https://github.com/NameYef/comp4805.git
```

### Production Environment

The platform is deployed and accessible at:

- **Frontend**: https://comp4805-frontend.calmsea-e0bbbb78.switzerlandnorth.azurecontainerapps.io/
- **Backend API**: (Azure Container Apps - internal)

### Starting the Development Environment

1. **Start all services** (frontend, backend, collector, PostgreSQL, MongoDB, Redis):

   ```bash
   docker compose -f build/docker-compose.dev.yml up --build
   ```

2. **Access the services**:

   - **Frontend**: http://localhost:5173
   - **Backend API**: http://localhost:8000
   - **API Documentation**: http://localhost:8000/docs (Swagger UI)
   - **PostgreSQL**: localhost:5432
   - **MongoDB**: localhost:27017
   - **Redis**: localhost:6379

3. **Stop all services**:

   ```bash
   docker compose -f build/docker-compose.dev.yml down
   ```

4. **Stop and remove volumes** (full cleanup):
   ```bash
   docker compose -f build/docker-compose.dev.yml down -v
   ```

**Available commands**:

- `reboot-dev`: Restart all containers (useful after code changes)
- `db-dev`: Connect to PostgreSQL development database via psql
- `mongo-dev`: Connect to MongoDB shell (project_dev database)

### Viewing Logs

Monitor backend logs to see print statements and agent execution details:

```bash
docker compose -f build/docker-compose.dev.yml logs -f backend
```

Monitor all services:

```bash
docker compose -f build/docker-compose.dev.yml logs -f
```

---

## Quick Start Guide

### Run Full Agent Analysis

Use the Playground page in the frontend (http://localhost:5173):

---

## License

This project is developed for academic purposes (COMP 4805).
