/**
 * Global store for managing Agent Lab state that persists across navigation.
 * Similar to analysisStore but for individual agent testing.
 */

import { runFundamentalAgent, runSentimentAgent, getErrorMessage, type IndividualAgentResponse } from './api';
import type { QueryState } from '../types/dashboard';

// Separate storage keys for each agent type
const FUNDAMENTAL_STORAGE_KEY = 'agentlab_fundamental_response';
const FUNDAMENTAL_QUERY_KEY = 'agentlab_fundamental_query';
const SENTIMENT_STORAGE_KEY = 'agentlab_sentiment_response';
const SENTIMENT_QUERY_KEY = 'agentlab_sentiment_query';
const LOADING_KEY = 'agentlab_is_loading';
const AGENT_TYPE_KEY = 'agentlab_agent_type';

type Listener = () => void;

export type AgentType = 'fundamental' | 'sentiment';

// Progress stages for individual agent
export type AgentProgressStage = 
  | 'idle'
  | 'fetching'
  | 'analyzing'
  | 'complete';

export interface AgentProgressInfo {
  stage: AgentProgressStage;
  message: string;
  subMessage?: string;
}

const FUNDAMENTAL_PROGRESS: Record<AgentProgressStage, AgentProgressInfo> = {
  idle: { stage: 'idle', message: '' },
  fetching: { 
    stage: 'fetching', 
    message: 'Fundamental agent is fetching data...',
    subMessage: 'Retrieving market data, news, earnings reports'
  },
  analyzing: { 
    stage: 'analyzing', 
    message: 'Fundamental agent is analyzing...',
    subMessage: 'Processing financial indicators and market trends'
  },
  complete: { stage: 'complete', message: 'Analysis complete' },
};

const SENTIMENT_PROGRESS: Record<AgentProgressStage, AgentProgressInfo> = {
  idle: { stage: 'idle', message: '' },
  fetching: { 
    stage: 'fetching', 
    message: 'Sentiment agent is fetching data...',
    subMessage: 'Scanning Twitter and Reddit for discussions'
  },
  analyzing: { 
    stage: 'analyzing', 
    message: 'Sentiment agent is analyzing...',
    subMessage: 'Processing social media sentiment and trends'
  },
  complete: { stage: 'complete', message: 'Analysis complete' },
};

interface AgentLabStore {
  isLoading: boolean;
  response: IndividualAgentResponse | null;
  error: string | null;
  queryState: QueryState | null;
  agentType: AgentType;
  progressStage: AgentProgressStage;
}

// Global state
let state: AgentLabStore = {
  isLoading: false,
  response: null,
  error: null,
  queryState: null,
  agentType: 'fundamental',
  progressStage: 'idle',
};

// Subscribers for state changes
const listeners: Set<Listener> = new Set();

// Helper to get storage keys for current agent type
function getStorageKeys(agentType: AgentType) {
  return agentType === 'fundamental'
    ? { response: FUNDAMENTAL_STORAGE_KEY, query: FUNDAMENTAL_QUERY_KEY }
    : { response: SENTIMENT_STORAGE_KEY, query: SENTIMENT_QUERY_KEY };
}

// Initialize state from sessionStorage
function initializeFromStorage() {
  try {
    const storedAgentType = sessionStorage.getItem(AGENT_TYPE_KEY) as AgentType | null;
    const agentType = storedAgentType || 'fundamental';
    const keys = getStorageKeys(agentType);
    
    const storedResponse = sessionStorage.getItem(keys.response);
    const storedQuery = sessionStorage.getItem(keys.query);
    const storedLoading = sessionStorage.getItem(LOADING_KEY);
    
    state.agentType = agentType;
    
    if (storedResponse) {
      state.response = JSON.parse(storedResponse);
    }
    
    if (storedQuery) {
      state.queryState = JSON.parse(storedQuery);
    }
    
    // If loading was in progress but page was refreshed, clear loading state
    if (storedLoading === 'true' && !pendingRequest) {
      sessionStorage.removeItem(LOADING_KEY);
    }
  } catch (err) {
    console.error('Failed to restore from storage:', err);
    sessionStorage.removeItem(FUNDAMENTAL_STORAGE_KEY);
    sessionStorage.removeItem(FUNDAMENTAL_QUERY_KEY);
    sessionStorage.removeItem(SENTIMENT_STORAGE_KEY);
    sessionStorage.removeItem(SENTIMENT_QUERY_KEY);
    sessionStorage.removeItem(LOADING_KEY);
    sessionStorage.removeItem(AGENT_TYPE_KEY);
  }
}

// Pending request promise
let pendingRequest: Promise<void> | null = null;

function notifyListeners() {
  listeners.forEach(listener => listener());
}

function setState(updates: Partial<AgentLabStore>) {
  state = { ...state, ...updates };
  
  const keys = getStorageKeys(state.agentType);
  
  // Persist to sessionStorage
  try {
    if (updates.response !== undefined) {
      if (updates.response) {
        sessionStorage.setItem(keys.response, JSON.stringify(updates.response));
      } else {
        sessionStorage.removeItem(keys.response);
      }
    }
    
    if (updates.queryState !== undefined) {
      if (updates.queryState) {
        sessionStorage.setItem(keys.query, JSON.stringify(updates.queryState));
      } else {
        sessionStorage.removeItem(keys.query);
      }
    }
    
    if (updates.agentType !== undefined) {
      sessionStorage.setItem(AGENT_TYPE_KEY, updates.agentType);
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

export function getAgentLabState(): AgentLabStore {
  return state;
}

export function getAgentProgressInfo(): AgentProgressInfo {
  const progressMessages = state.agentType === 'fundamental' 
    ? FUNDAMENTAL_PROGRESS 
    : SENTIMENT_PROGRESS;
  return progressMessages[state.progressStage];
}

export function subscribe(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function setAgentType(agentType: AgentType): void {
  // Switch agent type and restore its saved state
  if (agentType !== state.agentType) {
    clearProgressTimer();
    
    // Get stored data for the new agent type
    const keys = getStorageKeys(agentType);
    let response: IndividualAgentResponse | null = null;
    let queryState: QueryState | null = null;
    
    try {
      const storedResponse = sessionStorage.getItem(keys.response);
      const storedQuery = sessionStorage.getItem(keys.query);
      
      if (storedResponse) {
        response = JSON.parse(storedResponse);
      }
      if (storedQuery) {
        queryState = JSON.parse(storedQuery);
      }
    } catch (err) {
      console.error('Failed to restore agent state:', err);
    }
    
    // Update state with the new agent type and its saved data
    state = {
      ...state,
      agentType,
      response,
      queryState,
      error: null,
      progressStage: 'idle',
      isLoading: false,
    };
    
    sessionStorage.setItem(AGENT_TYPE_KEY, agentType);
    notifyListeners();
  }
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
  
  // Typical timing for individual agent:
  // - Fetching: ~10 seconds
  // - Analyzing: ~20 seconds
  
  // Start with fetching
  setState({ progressStage: 'fetching' });
  
  // Move to analyzing after ~10 seconds
  progressTimer = setTimeout(() => {
    if (state.isLoading) {
      setState({ progressStage: 'analyzing' });
    }
  }, 10000);
}

export async function runAgent(
  ticker: string,
  query: string,
  queryState: QueryState,
  agentType: AgentType,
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
    agentType,
    progressStage: 'idle',
  });
  
  // Start progress simulation
  startProgressSimulation();
  
  pendingRequest = (async () => {
    try {
      const payload = {
        ticker,
        queries: [query],
        ml_context: undefined,
        model_name: model,
      };

      const response = agentType === 'fundamental'
        ? await runFundamentalAgent(payload)
        : await runSentimentAgent(payload);
      
      clearProgressTimer();
      setState({
        response,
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
      console.error('Agent run failed:', err);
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
