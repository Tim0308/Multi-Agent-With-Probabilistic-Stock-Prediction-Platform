-- Backtest Signals Table
-- Stores AI agent predictions for backtesting performance evaluation

CREATE TABLE IF NOT EXISTS backtest_signals (
    id SERIAL PRIMARY KEY,
    
    -- Backtest period metadata
    backtest_start_date DATE NOT NULL,
    backtest_end_date DATE NOT NULL,
    prediction_date DATE NOT NULL,
    period_days INTEGER NOT NULL,
    
    -- Stock information
    ticker VARCHAR(10) NOT NULL,
    
    -- AI prediction
    signal VARCHAR(10) NOT NULL CHECK (signal IN ('buy', 'sell', 'hold')),
    confidence_score DECIMAL(5, 4) NOT NULL CHECK (confidence_score >= 0 AND confidence_score <= 1),
    probability DECIMAL(5, 4) NOT NULL CHECK (probability >= 0 AND probability <= 1),
    
    -- Actual outcome (calculated from ohlcv data)
    forward_return_positive SMALLINT CHECK (forward_return_positive IN (0, 1)),
    forward_return_pct DECIMAL(10, 6),
    
    -- Timestamps
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    -- Indexes for efficient querying
    CONSTRAINT unique_backtest_signal UNIQUE (backtest_start_date, backtest_end_date, prediction_date, ticker, period_days)
);

-- Create indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_backtest_signals_ticker ON backtest_signals(ticker);
CREATE INDEX IF NOT EXISTS idx_backtest_signals_prediction_date ON backtest_signals(prediction_date);
CREATE INDEX IF NOT EXISTS idx_backtest_signals_backtest_period ON backtest_signals(backtest_start_date, backtest_end_date);
CREATE INDEX IF NOT EXISTS idx_backtest_signals_ticker_date ON backtest_signals(ticker, prediction_date);

-- Comments for documentation
COMMENT ON TABLE backtest_signals IS 'Stores AI agent predictions for backtesting stock performance';
COMMENT ON COLUMN backtest_signals.backtest_start_date IS 'Start date of the entire backtest period';
COMMENT ON COLUMN backtest_signals.backtest_end_date IS 'End date of the entire backtest period';
COMMENT ON COLUMN backtest_signals.prediction_date IS 'The "Today is" date used for this prediction';
COMMENT ON COLUMN backtest_signals.period_days IS 'Prediction horizon in days (1, 7, 14, 30)';
COMMENT ON COLUMN backtest_signals.signal IS 'Trading signal: buy, sell, or hold';
COMMENT ON COLUMN backtest_signals.confidence_score IS 'CIO agent confidence score (0-1)';
COMMENT ON COLUMN backtest_signals.probability IS 'Probability of stock going up (0-1)';
COMMENT ON COLUMN backtest_signals.forward_return_positive IS 'Actual outcome: 1 if return was positive, 0 if negative or zero';
COMMENT ON COLUMN backtest_signals.forward_return_pct IS 'Actual forward return percentage over the period';
