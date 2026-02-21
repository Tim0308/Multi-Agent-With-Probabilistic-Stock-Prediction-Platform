/**
 * Global store for managing analysis state that persists across navigation.
 * This allows the analysis request to continue running even when the user
 * navigates away from the Playground page.
 */

import { analyzeStock, getErrorMessage } from './api';
import type { AnalysisResponse, QueryState } from '../types/dashboard';

const STORAGE_KEY = 'playground_last_response';
const QUERY_STATE_KEY = 'playground_query_state';
const LOADING_KEY = 'playground_is_loading';

type Listener = () => void;

// Progress stages matching the backend pipeline
export type ProgressStage = 
  | 'idle'
  | 'orchestrator'
  | 'agents'
  | 'cio'
  | 'complete';

export interface ProgressInfo {
  stage: ProgressStage;
  message: string;
  subMessage?: string;
}

const PROGRESS_MESSAGES: Record<ProgressStage, ProgressInfo> = {
  idle: { stage: 'idle', message: '' },
  orchestrator: { 
    stage: 'orchestrator', 
    message: 'Orchestrator is refining your query...',
    subMessage: 'Extracting ticker, time period, and creating analysis plans'
  },
  agents: { 
    stage: 'agents', 
    message: 'Agents are analyzing data...',
    subMessage: 'Fundamental agent reading market data • Sentiment agent scanning social media'
  },
  cio: { 
    stage: 'cio', 
    message: 'CIO is making the final decision...',
    subMessage: 'Aggregating insights and calculating probabilities'
  },
  complete: { stage: 'complete', message: 'Analysis complete' },
};

interface AnalysisStore {
  isLoading: boolean;
  response: AnalysisResponse | null;
  error: string | null;
  queryState: QueryState | null;
  progressStage: ProgressStage;
}

// Global state
let state: AnalysisStore = {
  isLoading: false,
  response: null,
  error: null,
  queryState: null,
  progressStage: 'idle',
};

// Subscribers for state changes
const listeners: Set<Listener> = new Set();

// Initialize state from sessionStorage
function initializeFromStorage() {
  try {
    const storedResponse = sessionStorage.getItem(STORAGE_KEY);
    const storedQuery = sessionStorage.getItem(QUERY_STATE_KEY);
    const storedLoading = sessionStorage.getItem(LOADING_KEY);
    
    if (storedResponse) {
      state.response = JSON.parse(storedResponse);
    }
    
    if (storedQuery) {
      state.queryState = JSON.parse(storedQuery);
    }
    
    // If loading was in progress but page was refreshed, clear loading state
    // (the request would have been lost on refresh)
    if (storedLoading === 'true' && !pendingRequest) {
      sessionStorage.removeItem(LOADING_KEY);
    }
  } catch (err) {
    console.error('Failed to restore from storage:', err);
    sessionStorage.removeItem(STORAGE_KEY);
    sessionStorage.removeItem(QUERY_STATE_KEY);
    sessionStorage.removeItem(LOADING_KEY);
  }
}

// Pending request promise
let pendingRequest: Promise<void> | null = null;

function notifyListeners() {
  listeners.forEach(listener => listener());
}

function setState(updates: Partial<AnalysisStore>) {
  state = { ...state, ...updates };
  
  // Persist to sessionStorage
  try {
    if (updates.response !== undefined) {
      if (updates.response) {
        sessionStorage.setItem(STORAGE_KEY, JSON.stringify(updates.response));
      } else {
        sessionStorage.removeItem(STORAGE_KEY);
      }
    }
    
    if (updates.queryState !== undefined) {
      if (updates.queryState) {
        sessionStorage.setItem(QUERY_STATE_KEY, JSON.stringify(updates.queryState));
      } else {
        sessionStorage.removeItem(QUERY_STATE_KEY);
      }
    }
    
    if (updates.isLoading !== undefined) {
      if (updates.isLoading) {
        sessionStorage.setItem(LOADING_KEY, 'true');
      } else {
        sessionStorage.removeItem(LOADING_KEY);
      }
    }
  } catch (err) {
    console.error('Failed to save to storage:', err);
  }
  
  notifyListeners();
}

export function getAnalysisState(): AnalysisStore {
  return state;
}

export function getProgressInfo(): ProgressInfo {
  return PROGRESS_MESSAGES[state.progressStage];
}

export function subscribe(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

// Progress stage timer handle
let progressTimer: ReturnType<typeof setTimeout> | null = null;

function clearProgressTimer() {
  if (progressTimer) {
    clearTimeout(progressTimer);
    progressTimer = null;
  }
}

function startProgressSimulation() {
  clearProgressTimer();
  
  // Typical timing based on backend:
  // - Orchestrator: ~12 seconds
  // - Agents (parallel): ~35 seconds  
  // - CIO: remaining time
  
  // Start with orchestrator
  setState({ progressStage: 'orchestrator' });
  
  // Move to agents after ~12 seconds
  progressTimer = setTimeout(() => {
    if (state.isLoading) {
      setState({ progressStage: 'agents' });
      
      // Move to CIO after ~35 more seconds
      progressTimer = setTimeout(() => {
        if (state.isLoading) {
          setState({ progressStage: 'cio' });
        }
      }, 35000);
    }
  }, 12000);
}

export async function runAnalysis(
  query: string,
  queryState: QueryState,
  model?: string
): Promise<void> {
  // If already loading, don't start another request
  if (state.isLoading && pendingRequest) {
    return pendingRequest;
  }
  
  setState({
    isLoading: true,
    error: null,
    queryState,
    progressStage: 'idle',
  });
  
  // Start progress simulation
  startProgressSimulation();
  
  pendingRequest = (async () => {
    try {
      const result = await analyzeStock(query, model);
      clearProgressTimer();
      setState({
        response: result,
        isLoading: false,
        progressStage: 'complete',
      });
    } catch (err) {
      clearProgressTimer();
      const errorMessage = getErrorMessage(err);
      setState({
        error: errorMessage,
        isLoading: false,
        progressStage: 'idle',
      });
      console.error('Analysis failed:', err);
    } finally {
      pendingRequest = null;
    }
  })();
  
  return pendingRequest;
}

export function clearResults(): void {
  clearProgressTimer();
  setState({
    response: null,
    error: null,
    queryState: null,
    isLoading: false,
    progressStage: 'idle',
  });
}

export function dismissError(): void {
  setState({ error: null });
}

// Initialize on module load
initializeFromStorage();
