// Available stock tickers from backend config
// These are the stocks our system has data for

export const AVAILABLE_TICKERS = {
    mag7: ['NVDA', 'TSLA', 'AAPL', 'META', 'NFLX', 'AMZN', 'GOOGL'],
    spec: ['ORCL', 'PLTR', 'APP', 'RDDT', 'TSM', 'ACHR', 'OKLO', 'HOOD', 'COIN', 'MSTR', 'AMD', 'SOFI', 'GME', 'CVNA', 'BB', 'IBM', 'GE', 'BA'],
} as const;

// Flattened list of all available tickers
export const ALL_TICKERS = [...AVAILABLE_TICKERS.mag7, ...AVAILABLE_TICKERS.spec];

// Ticker display names/descriptions
export const TICKER_INFO: Record<string, { name: string; category: 'mag7' | 'spec' }> = {
    // Magnificent 7
    'NVDA': { name: 'NVIDIA', category: 'mag7' },
    'TSLA': { name: 'Tesla', category: 'mag7' },
    'AAPL': { name: 'Apple', category: 'mag7' },
    'META': { name: 'Meta (Facebook)', category: 'mag7' },
    'NFLX': { name: 'Netflix', category: 'mag7' },
    'AMZN': { name: 'Amazon', category: 'mag7' },
    'GOOGL': { name: 'Alphabet (Google)', category: 'mag7' },

    // Speculative/Growth Stocks
    'ORCL': { name: 'Oracle', category: 'spec' },
    'PLTR': { name: 'Palantir', category: 'spec' },
    'APP': { name: 'AppLovin', category: 'spec' },
    'RDDT': { name: 'Reddit', category: 'spec' },
    'TSM': { name: 'Taiwan Semiconductor', category: 'spec' },
    'ACHR': { name: 'Archer Aviation', category: 'spec' },
    'OKLO': { name: 'Oklo', category: 'spec' },
    'HOOD': { name: 'Robinhood', category: 'spec' },
    'COIN': { name: 'Coinbase', category: 'spec' },
    'MSTR': { name: 'MicroStrategy', category: 'spec' },
    'AMD': { name: 'AMD', category: 'spec' },
    'SOFI': { name: 'SoFi', category: 'spec' },
    'GME': { name: 'GameStop', category: 'spec' },
    'CVNA': { name: 'Carvana', category: 'spec' },
    'BB': { name: 'BlackBerry', category: 'spec' },
    'IBM': { name: 'IBM', category: 'spec' },
    'GE': { name: 'General Electric', category: 'spec' },
    'BA': { name: 'Boeing', category: 'spec' },
};
