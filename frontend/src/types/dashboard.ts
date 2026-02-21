/**
 * Type definitions for the Interactive CIO Dashboard
 * Mirrors backend Python models for analysis responses
 */

// Time horizon options
export type TimeHorizon = '1d' | '7d' | '14d' | '30d';

// Decision types
export type Decision = 'BUY' | 'SELL' | 'HOLD';

// Question types for query builder
export type QuestionType = 'up_any' | 'up_threshold' | 'down_threshold';

// Query state for persistence
export interface QueryState {
  ticker: string;
  horizon: TimeHorizon;
  threshold?: number;
  model?: string;
  analysisDate?: string;
}

/**
 * ML Baseline probability result from LSTM predictions
 */
export interface MLProbabilityResult {
    horizon: TimeHorizon;
    mean_return: number;
    std_dev: number;
    prob_positive: number;
    prob_threshold?: number;
    threshold_value?: number;
}

/**
 * Probability event from agent analysis
 */
export interface ProbabilityEvent {
    event: string;
    probability: number;
    confidence?: number;
}

/**
 * Orchestrator output with refined query
 */
export interface OrchestratorOutput {
    refined_query: string;
    ml_baseline: {
        mean_return: number;
        std_dev: number;
        prob_positive: number;
        horizon: TimeHorizon;
        threshold_value?: number;
    };
    ticker: string;
    time_period: TimeHorizon;
    date_of_request: string;
    fundamental_plans?: {
        queries: string[];
    };
    sentiment_plans?: {
        queries: string[];
    };
}

/**
 * Fundamental agent analysis output
 */
export interface FundamentalOutput {
    analysis: string;
    output: ProbabilityEvent[] | {
        probabilities?: ProbabilityEvent[];
        recommendation?: string;
    };
    sources_used?: Record<string, number>;  // {news: 5, earnings: 2, fred: 3}
}

/**
 * Sentiment agent analysis output
 */
export interface SentimentOutput {
    analysis: string;
    output: ProbabilityEvent[] | {
        probabilities?: ProbabilityEvent[];
        sentiment_summary?: string;
    };
    sources_breakdown?: {
        twitter?: number;
        reddit?: number;
    };
}

/**
 * CIO final decision
 */
export interface FinalDecision {
    decision: Decision;
    weighted_probability: number;
    confidence: number;
    rationale: string;
    fundamental_contribution?: string;
    sentiment_contribution?: string;
}

/**
 * Pipeline timing information
 */
export interface Timings {
    orchestrator_ms: number;
    fundamental_ms: number;
    sentiment_ms: number;
    cio_ms: number;
    total_ms: number;
    parallel_execution_ms?: number;
}

/**
 * Complete analysis response
 */
export interface AnalysisResponse {
    run_id?: string;
    timestamp?: string;
    user_query?: string;
    orchestrator_output: OrchestratorOutput;
    ml_baseline: MLProbabilityResult;
    fundamental_output: FundamentalOutput;
    sentiment_output: SentimentOutput;
    final_decision: FinalDecision;
    timings: Timings;
}

/**
 * Historical run record
 */
export interface HistoricalRun {
    id: string;
    timestamp: string;
    response: AnalysisResponse;
}

/**
 * System health status
 */
export interface SystemHealth {
    orchestrator: 'healthy' | 'degraded' | 'down';
    fundamental_agent: 'healthy' | 'degraded' | 'down';
    sentiment_agent: 'healthy' | 'degraded' | 'down';
    cio_agent: 'healthy' | 'degraded' | 'down';
    ml_baseline: 'healthy' | 'degraded' | 'down';
}

/**
 * Usage metrics
 */
export interface UsageMetrics {
    queries_24h: number;
    top_tickers: Array<{ ticker: string; count: number }>;
}
