-- Analysis Runs Table
-- Stores interactive CIO analysis results for history and exploration
-- Replaces JSONL file storage with proper database storage

CREATE TABLE IF NOT EXISTS analysis_runs (
    -- Primary identification
    id BIGSERIAL PRIMARY KEY,
    run_id UUID UNIQUE NOT NULL DEFAULT gen_random_uuid(),
    
    -- Timestamps
    timestamp TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    
    -- Query metadata
    user_query TEXT NOT NULL,
    
    -- Quick access fields (denormalized for performance)
    ticker VARCHAR(10) NOT NULL,
    analysis_date DATE NOT NULL,
    time_horizon VARCHAR(10) NOT NULL,  -- '1d', '7d', '14d', '30d'
    
    -- Final decision summary (denormalized for fast filtering)
    decision VARCHAR(10) NOT NULL CHECK (decision IN ('BUY', 'SELL', 'HOLD')),
    weighted_probability DECIMAL(5, 4) NOT NULL CHECK (weighted_probability >= 0 AND weighted_probability <= 1),
    confidence DECIMAL(5, 4) NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    
    -- Full structured data stored as JSONB for flexibility
    orchestrator_output JSONB NOT NULL,
    ml_baseline JSONB NOT NULL,
    fundamental_output JSONB NOT NULL,
    sentiment_output JSONB NOT NULL,
    final_decision JSONB NOT NULL,
    timings JSONB NOT NULL,
    
    -- Status tracking
    status VARCHAR(20) DEFAULT 'success' CHECK (status IN ('success', 'error', 'partial')),
    error TEXT
);

-- Performance indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_analysis_runs_timestamp ON analysis_runs(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_analysis_runs_ticker ON analysis_runs(ticker);
CREATE INDEX IF NOT EXISTS idx_analysis_runs_decision ON analysis_runs(decision);
CREATE INDEX IF NOT EXISTS idx_analysis_runs_analysis_date ON analysis_runs(analysis_date DESC);
CREATE INDEX IF NOT EXISTS idx_analysis_runs_ticker_date ON analysis_runs(ticker, analysis_date DESC);
CREATE INDEX IF NOT EXISTS idx_analysis_runs_run_id ON analysis_runs(run_id);
CREATE INDEX IF NOT EXISTS idx_analysis_runs_status ON analysis_runs(status);

-- JSONB indexes for querying nested data
CREATE INDEX IF NOT EXISTS idx_analysis_runs_orchestrator ON analysis_runs USING gin(orchestrator_output);
CREATE INDEX IF NOT EXISTS idx_analysis_runs_ml_baseline ON analysis_runs USING gin(ml_baseline);
CREATE INDEX IF NOT EXISTS idx_analysis_runs_final_decision ON analysis_runs USING gin(final_decision);

-- Full-text search on rationale (requires pg_trgm extension)
-- Uncomment if you have pg_trgm installed:
-- CREATE EXTENSION IF NOT EXISTS pg_trgm;
-- CREATE INDEX IF NOT EXISTS idx_analysis_runs_rationale_fts ON analysis_runs 
--     USING gin((final_decision->>'rationale') gin_trgm_ops);

-- Documentation comments
COMMENT ON TABLE analysis_runs IS 'Stores interactive CIO analysis results from the Playground';
COMMENT ON COLUMN analysis_runs.run_id IS 'Unique identifier returned to frontend';
COMMENT ON COLUMN analysis_runs.timestamp IS 'When the analysis was run (from response)';
COMMENT ON COLUMN analysis_runs.user_query IS 'Original user query string';
COMMENT ON COLUMN analysis_runs.ticker IS 'Stock ticker symbol (denormalized from orchestrator_output)';
COMMENT ON COLUMN analysis_runs.analysis_date IS 'The "Today is X" date used for analysis';
COMMENT ON COLUMN analysis_runs.time_horizon IS 'Prediction horizon: 1d, 7d, 14d, or 30d';
COMMENT ON COLUMN analysis_runs.decision IS 'CIO final decision: BUY, SELL, or HOLD';
COMMENT ON COLUMN analysis_runs.weighted_probability IS 'CIO weighted probability (0-1)';
COMMENT ON COLUMN analysis_runs.confidence IS 'CIO confidence score (0-1)';
COMMENT ON COLUMN analysis_runs.orchestrator_output IS 'Full orchestrator output as JSONB';
COMMENT ON COLUMN analysis_runs.ml_baseline IS 'ML baseline predictions as JSONB';
COMMENT ON COLUMN analysis_runs.fundamental_output IS 'Fundamental agent analysis as JSONB';
COMMENT ON COLUMN analysis_runs.sentiment_output IS 'Sentiment agent analysis as JSONB';
COMMENT ON COLUMN analysis_runs.final_decision IS 'Complete CIO decision with rationale as JSONB';
COMMENT ON COLUMN analysis_runs.timings IS 'Pipeline timing information as JSONB';
COMMENT ON COLUMN analysis_runs.status IS 'Analysis status: success, error, or partial';
COMMENT ON COLUMN analysis_runs.error IS 'Error message if status is error';

