import type {
    AnalysisResponse,
    FinalDecision,
    FundamentalOutput,
    HistoricalRun,
    MLProbabilityResult,
    SentimentOutput,
    SystemHealth,
    TimeHorizon,
    UsageMetrics,
} from '../types/dashboard';

/**
 * Generate mock ML baseline prediction
 */
export function generateMockMLBaseline(
    _ticker: string,
    horizon: TimeHorizon
): MLProbabilityResult {
    const means: Record<TimeHorizon, number> = {
        '1d': 0.5,
        '7d': 2.1,
        '14d': 3.4,
        '30d': 5.2,
    };

    const stds: Record<TimeHorizon, number> = {
        '1d': 1.8,
        '7d': 3.9,
        '14d': 5.1,
        '30d': 7.3,
    };

    return {
        horizon,
        mean_return: means[horizon] * (Math.random() * 0.4 + 0.8),
        std_dev: stds[horizon] * (Math.random() * 0.3 + 0.85),
        prob_positive: 0.55 + Math.random() * 0.15,
        prob_threshold: Math.random() * 0.5 + 0.2,
        threshold_value: 5.0,
    };
}

/**
 * Generate mock fundamental analysis
 */
export function generateMockFundamental(ticker: string): FundamentalOutput {
    const sentiments = [
        'moderately bullish',
        'strongly bullish',
        'neutral',
        'moderately bearish',
    ];
    const sentiment = sentiments[Math.floor(Math.random() * sentiments.length)];

    return {
        analysis: `Based on fundamental analysis of ${ticker}:\n\n• Revenue growth remains strong at 12% YoY, driven by expanding market share in cloud computing and AI infrastructure.\n• Gross margins improved to 68%, reflecting operational efficiency and pricing power.\n• P/E ratio of 32 is elevated but justified by growth trajectory and competitive moat.\n• Recent earnings beat expectations by 8%, with management raising forward guidance.\n• FRED economic indicators show favorable macroeconomic conditions for tech sector.\n• Institutional ownership increased by 3% this quarter, signaling confidence.\n\nOverall assessment: ${sentiment} outlook for the specified time horizon.`,
        output: {
            probabilities: [
                { event: 'up_in_14d', probability: 0.62 + Math.random() * 0.15 },
                { event: 'up_5pct_14d', probability: 0.42 + Math.random() * 0.15 },
            ],
            recommendation: sentiment,
        },
        sources_used: {
            'EDGAR Filings': 5,
            'FRED Economic Data': 3,
            'News Articles': 12,
            'Earnings Transcripts': 2,
        },
    };
}

/**
 * Generate mock sentiment analysis
 */
export function generateMockSentiment(ticker: string): SentimentOutput {
    const sentiments = [
        'overwhelmingly positive',
        'moderately positive',
        'mixed',
        'moderately negative',
    ];
    const sentiment = sentiments[Math.floor(Math.random() * sentiments.length)];

    return {
        analysis: `Social media sentiment analysis for ${ticker}:\n\n• Twitter: ${sentiment} trending, with 73% positive mentions over the past 7 days.\n• Reddit: Active discussions in r/wallstreetbets and r/stocks, predominantly bullish sentiment at 68%.\n• Key themes: Product launches, AI developments, and market positioning.\n• Sentiment velocity increasing, suggesting growing retail interest.\n• Influencer sentiment scores: 7.2/10 (bullish).\n\nSentiment momentum strongly  suggests near-term upward price pressure.`,
        output: {
            probabilities: [
                { event: 'up_in_14d', probability: 0.68 + Math.random() * 0.12 },
                { event: 'up_5pct_14d', probability: 0.48 + Math.random() * 0.12 },
            ],
            sentiment_summary: sentiment,
        },
        sources_breakdown: {
            twitter: 734,
            reddit: 289,
        },
    };
}

/**
 * Generate mock CIO decision
 */
export function generateMockCIODecision(
    mlProb: number,
    fundProb: number,
    sentProb: number
): FinalDecision {
    const weightedProb = mlProb * 0.3 + fundProb * 0.4 + sentProb * 0.3;
    let decision: 'BUY' | 'SELL' | 'HOLD' = 'HOLD';

    if (weightedProb > 0.6) decision = 'BUY';
    else if (weightedProb < 0.4) decision = 'SELL';

    return {
        decision,
        weighted_probability: weightedProb,
        confidence: 0.7 + Math.random() * 0.2,
        rationale: `After analyzing all available data sources, I recommend a ${decision} position. The ML baseline indicates a ${(mlProb * 100).toFixed(0)}% probability of positive movement, fundamental analysis suggests ${(fundProb * 100).toFixed(0)}% likelihood with strong revenue growth and market positioning, while sentiment analysis shows ${(sentProb * 100).toFixed(0)}% probability with ${sentProb > 0.6 ? 'positive' : 'mixed'} social momentum. The weighted probability of ${(weightedProb * 100).toFixed(1)}% combined with current market conditions supports this decision.`,
        fundamental_contribution: `Fundamental factors contribute ${(fundProb * 100).toFixed(0)}% confidence based on strong financials and positive earnings trajectory.`,
        sentiment_contribution: `Sentiment indicators show ${(sentProb * 100).toFixed(0)}% probability with increasing social media momentum.`,
    };
}

/**
 * Generate complete mock analysis response
 */
export function generateMockAnalysisResponse(
    ticker: string,
    horizon: TimeHorizon,
    query: string
): AnalysisResponse {
    const mlBaseline = generateMockMLBaseline(ticker, horizon);
    const fundamental = generateMockFundamental(ticker);
    const sentiment = generateMockSentiment(ticker);

    const mlProb = mlBaseline.prob_positive;
    const fundProbabilities = Array.isArray(fundamental.output) 
        ? fundamental.output 
        : fundamental.output.probabilities || [];
    const sentProbabilities = Array.isArray(sentiment.output)
        ? sentiment.output
        : sentiment.output.probabilities || [];
    const fundProb = fundProbabilities[0]?.probability || 0.6;
    const sentProb = sentProbabilities[0]?.probability || 0.65;

    return {
        orchestrator_output: {
            refined_query: query,
            ticker,
            time_period: horizon,
            date_of_request: new Date().toISOString().split('T')[0],
            ml_baseline: mlBaseline,
            fundamental_plans: {
                queries: [
                    'Fetch latest earnings report',
                    'Analyze FRED economic indicators',
                    'Review recent news sentiment',
                    'Check insider trading activity',
                ],
            },
            sentiment_plans: {
                queries: [
                    'Analyze Twitter sentiment for past 7 days',
                    'Review Reddit discussions',
                    'Check influencer mentions',
                ],
            },
        },
        ml_baseline: mlBaseline,
        fundamental_output: fundamental,
        sentiment_output: sentiment,
        final_decision: generateMockCIODecision(mlProb, fundProb, sentProb),
        timings: {
            orchestrator_ms: 120 + Math.random() * 80,
            fundamental_ms: 2100 + Math.random() * 900,
            sentiment_ms: 1800 + Math.random() * 700,
            cio_ms: 1500 + Math.random() * 600,
            total_ms: 5520 + Math.random() * 2000,
        },
    };
}

/**
 * Generate mock historical runs
 */
export function generateMockHistory(count = 10): HistoricalRun[] {
    const tickers = ['NVDA', 'AAPL', 'TSLA', 'MSFT', 'GOOGL', 'META', 'AMZN'];
    const horizons: TimeHorizon[] = ['1d', '7d', '14d', '30d'];
    const history: HistoricalRun[] = [];

    for (let i = 0; i < count; i++) {
        const ticker = tickers[Math.floor(Math.random() * tickers.length)];
        const horizon = horizons[Math.floor(Math.random() * horizons.length)];
        const date = new Date();
        date.setDate(date.getDate() - i * 2);

        history.push({
            id: `run-${i}`,
            timestamp: date.toISOString(),
            response: generateMockAnalysisResponse(
                ticker,
                horizon,
                `Analyze the probability of ${ticker} going up in the next ${horizon}`
            ),
        });
    }

    return history;
}

/**
 * Generate mock system health
 */
export function generateMockSystemHealth(): SystemHealth {
    const statuses: Array<'healthy' | 'degraded' | 'down'> = [
        'healthy',
        'healthy',
        'healthy',
        'degraded',
    ];

    return {
        orchestrator: statuses[Math.floor(Math.random() * 3)],
        fundamental_agent: statuses[Math.floor(Math.random() * 3)],
        sentiment_agent: statuses[Math.floor(Math.random() * 3)],
        cio_agent: statuses[Math.floor(Math.random() * 3)],
        ml_baseline: statuses[Math.floor(Math.random() * 3)],
    };
}

/**
 * Generate mock usage metrics
 */
export function generateMockUsageMetrics(): UsageMetrics {
    return {
        queries_24h: 147,
        top_tickers: [
            { ticker: 'NVDA', count: 42 },
            { ticker: 'AAPL', count: 31 },
            { ticker: 'TSLA', count: 28 },
            { ticker: 'MSFT', count: 19 },
            { ticker: 'GOOGL', count: 15 },
        ],
    };
}
