/// <reference types="vite/client" />
import axios, { AxiosError, type AxiosInstance, type InternalAxiosRequestConfig, type AxiosResponse } from 'axios';
import type {
    AnalysisResponse,
    TimeHorizon,
} from '../types/dashboard';

// API Configuration
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

// ML Baseline Response Type (matches backend)
export interface HorizonPrediction {
    horizon: TimeHorizon;
    mean_return: number;
    std_dev: number;
    prob_positive: number;
    prob_threshold?: number;
    threshold_value?: number;
}

export interface MLBaselineResponse {
    ticker: string;
    date: string;
    predictions: HorizonPrediction[];
}

// Create axios instance with default config
const apiClient: AxiosInstance = axios.create({
    baseURL: API_BASE_URL,
    timeout: 500000, // 8+ minutes - allows for multiple retries across all agents
    headers: {
        'Content-Type': 'application/json',
    },
});

// Request interceptor
apiClient.interceptors.request.use(
    (config: InternalAxiosRequestConfig) => {
        console.log(`API Request: ${config.method?.toUpperCase()} ${config.url}`);
        return config;
    },
    (error: unknown) => {
        console.error('API Request Error:', error);
        return Promise.reject(error);
    }
);

// Response interceptor
apiClient.interceptors.response.use(
    (response: AxiosResponse) => {
        console.log(`API Response: ${response.status} ${response.config.url}`);
        return response;
    },
    (error: AxiosError) => {
        if (error.response) {
            // Server responded with error status
            console.error(`API Error: ${error.response.status}`, error.response.data);
        } else if (error.request) {
            // Request made but no response
            console.error('API No Response:', error.request);
        } else {
            // Error setting up request
            console.error('API Setup Error:', error.message);
        }
        return Promise.reject(error);
    }
);

/**
 * Extract user-friendly error message from API error
 */
export function getErrorMessage(error: unknown): string {
    if (axios.isAxiosError(error)) {
        const axiosError = error as AxiosError<{ detail?: string }>;
        // Timeout error
        if (axiosError.code === 'ECONNABORTED') {
            return 'Analysis is taking longer than expected. The backend is still processing, please wait a moment and try again.';
        }
        // Backend responded with error
        if (axiosError.response?.data?.detail) {
            return axiosError.response.data.detail;
        }
        if (axiosError.response?.status === 404) {
            return 'API endpoint not found. Please check your backend configuration.';
        }
        if (axiosError.response?.status === 500) {
            return 'Server error occurred during analysis. Please try again.';
        }
        // No response from backend
        if (axiosError.request) {
            return 'Unable to connect to server. Please ensure the backend is running at ' + API_BASE_URL;
        }
    }
    return error instanceof Error ? error.message : 'An unknown error occurred';
}

/**
 * Call the full analysis pipeline
 * POST /agents/analyze
 */
export async function analyzeStock(
    query: string,
    model_name?: string
): Promise<AnalysisResponse> {
    try {
        const response = await apiClient.post<AnalysisResponse>('/agents/analyze', {
            query,
            model_name: model_name || 'gemini-2.5-flash-lite-preview-09-2025',
        });
        return response.data;
    } catch (error) {
        console.error('analyzeStock error:', error);
        throw error;
    }
}

/**
 * Individual Agent Response Types
 */
export interface IndividualAgentResponse {
    ticker: string;
    analysis: string;
    output: Array<{ event: string; probability: number }>;
    sources_used?: Record<string, number>;
    sources_breakdown?: { twitter: number; reddit: number };
    fetched_data_keys: string[];
    execution_time: number;
    error?: string;
}

/**
 * Run fundamental agent independently
 * POST /agents/fundamental
 */
export async function runFundamentalAgent(payload: {
    ticker: string;
    queries: string[];
    ml_context?: string;
    model_name?: string;
}): Promise<IndividualAgentResponse> {
    try {
        const response = await apiClient.post<IndividualAgentResponse>(
            '/agents/fundamental',
            payload
        );
        return response.data;
    } catch (error) {
        console.error('runFundamentalAgent error:', error);
        throw error;
    }
}

/**
 * Run sentiment agent independently
 * POST /agents/sentiment
 */
export async function runSentimentAgent(payload: {
    ticker: string;
    queries: string[];
    ml_context?: string;
    model_name?: string;
}): Promise<IndividualAgentResponse> {
    try {
        const response = await apiClient.post<IndividualAgentResponse>(
            '/agents/sentiment',
            payload
        );
        return response.data;
    } catch (error) {
        console.error('runSentimentAgent error:', error);
        throw error;
    }
}


/**
 * Get ML baseline predictions (LSTM only, no agents)
 * GET /ml/baseline
 */
export async function getMLBaseline(
    ticker: string,
    date?: string,
    horizons?: TimeHorizon[],
    threshold?: number
): Promise<MLBaselineResponse> {
    try {
        const params: Record<string, string | number> = {
            ticker: ticker.toUpperCase(),
        };

        if (date) {
            params.date = date;
        }

        if (horizons && horizons.length > 0) {
            params.horizons = horizons.join(',');
        }

        if (threshold !== undefined) {
            params.threshold = threshold;
        }

        const response = await apiClient.get<MLBaselineResponse>('/ml/baseline', {
            params,
        });

        return response.data;
    } catch (error) {
        console.error('getMLBaseline error:', error);
        throw error;
    }
}

/**
 * Check if backend is reachable
 */
export async function checkBackendHealth(): Promise<boolean> {
    try {
        await apiClient.get('/ping');
        return true;
    } catch {
        return false;
    }
}

/**
 * Get analysis run history with optional filters
 * GET /agents/history
 */
export interface HistoryFilters {
    ticker?: string;
    start_date?: string;
    end_date?: string;
    decision?: 'BUY' | 'SELL' | 'HOLD';
    limit?: number;
    offset?: number;
}

export interface HistoryResponse {
    total: number;
    count: number;
    offset: number;
    limit: number;
    runs: AnalysisResponse[];
}

export async function getAnalysisHistory(
    filters?: HistoryFilters
): Promise<HistoryResponse> {
    try {
        const params: Record<string, string | number> = {};

        if (filters?.ticker) params.ticker = filters.ticker;
        if (filters?.start_date) params.start_date = filters.start_date;
        if (filters?.end_date) params.end_date = filters.end_date;
        if (filters?.decision) params.decision = filters.decision;
        if (filters?.limit) params.limit = filters.limit;
        if (filters?.offset) params.offset = filters.offset;

        const response = await apiClient.get<HistoryResponse>('/agents/history', {
            params,
        });

        return response.data;
    } catch (error) {
        console.error('getAnalysisHistory error:', error);
        throw error;
    }
}

/**
 * Get a specific analysis run by ID
 * GET /agents/history/{run_id}
 */
export async function getAnalysisById(runId: string): Promise<AnalysisResponse> {
    try {
        const response = await apiClient.get<AnalysisResponse>(`/agents/history/${runId}`);
        return response.data;
    } catch (error) {
        console.error('getAnalysisById error:', error);
        throw error;
    }
}

/**
 * Delete a specific analysis run by ID
 * DELETE /agents/history/{run_id}
 */
export async function deleteAnalysis(runId: string): Promise<void> {
    try {
        await apiClient.delete(`/agents/history/${runId}`);
    } catch (error) {
        console.error('deleteAnalysis error:', error);
        throw error;
    }
}

/**
 * Get summary statistics about analysis history
 * GET /agents/history/stats/summary
 */
export interface HistoryStats {
    total_runs: number;
    by_decision: Record<string, number>;
    by_ticker: Record<string, number>;
    top_tickers: Array<{ ticker: string; count: number }>;
    recent_runs: Array<{
        ticker: string;
        timestamp: string;
        decision: string;
    }>;
}

export async function getHistoryStats(): Promise<HistoryStats> {
    try {
        const response = await apiClient.get<HistoryStats>('/agents/history/stats/summary');
        return response.data;
    } catch (error) {
        console.error('getHistoryStats error:', error);
        throw error;
    }
}

/**
 * Forecast Overlay Response Type (matches backend)
 */
export interface HorizonForecast {
    horizon: TimeHorizon;
    days: number;
    mean_prediction: number;
    std_dev: number;
    upper_band: number;  // mean + 1*sigma
    lower_band: number;  // mean - 1*sigma
    end_date: string;
    end_price: number | null;
    actual_return: number | null;
    within_band: boolean | null;
}

export interface ForecastOverlayData {
    ticker: string;
    prediction_date: string;
    start_price: number | null;
    horizons: HorizonForecast[];
    price_data: Array<{ date: string; price: number }>;
}

/**
 * Get forecast overlay data for visualization
 * GET /ml/forecast-overlay
 */
export async function getForecastOverlay(
    ticker: string,
    predictionDate: string
): Promise<ForecastOverlayData> {
    try {
        const response = await apiClient.get<ForecastOverlayData>('/ml/forecast-overlay', {
            params: {
                ticker: ticker.toUpperCase(),
                prediction_date: predictionDate,
            },
        });
        return response.data;
    } catch (error) {
        console.error('getForecastOverlay error:', error);
        throw error;
    }
}
