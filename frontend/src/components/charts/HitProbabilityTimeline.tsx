import { LineChart, Line, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend, ReferenceLine } from 'recharts';
import type { HorizonForecast } from '../../services/api';
import { useState } from 'react';

interface HitProbabilityTimelineProps {
  ticker: string;
  predictionDate: string;
  startPrice: number | null;
  horizons: HorizonForecast[];
  priceData: Array<{ date: string; price: number }>;
  defaultThresholds?: number[];
}

/**
 * Calculate cumulative probability for normal distribution
 */
function normalCDF(x: number, mean: number, stdDev: number): number {
  const z = (x - mean) / stdDev;
  const t = 1 / (1 + 0.2316419 * Math.abs(z));
  const d = 0.3989423 * Math.exp(-z * z / 2);
  const prob = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
  
  return z > 0 ? 1 - prob : prob;
}

/**
 * Hit Probability Timeline Component
 * Shows probability of reaching target returns over time
 */
export function HitProbabilityTimeline({
  ticker,
  predictionDate,
  startPrice,
  horizons,
  priceData,
  defaultThresholds = [5, 10, 15],
}: HitProbabilityTimelineProps) {
  const [activeThresholds, setActiveThresholds] = useState(defaultThresholds);

  // Safety checks
  if (!horizons || horizons.length === 0 || !priceData || priceData.length === 0 || !startPrice) {
    return (
      <div className="flex h-64 items-center justify-center text-muted-foreground">
        <p>No forecast data available</p>
      </div>
    );
  }

  // Sort horizons by days
  const sortedHorizons = [...horizons].sort((a, b) => a.days - b.days);

  // Transform data - calculate hit probabilities for each threshold at each date
  const chartData = priceData.map((point) => {
    const dateObj = new Date(point.date);
    const predDateObj = new Date(predictionDate);
    const daysSincePrediction = (dateObj.getTime() - predDateObj.getTime()) / (1000 * 60 * 60 * 24);
    
    // Find appropriate horizon
    let selectedHorizon = sortedHorizons[sortedHorizons.length - 1];
    for (const h of sortedHorizons) {
      if (daysSincePrediction <= h.days) {
        selectedHorizon = h;
        break;
      }
    }
    
    // Calculate progress
    const endDateObj = new Date(selectedHorizon.end_date);
    const totalDays = (endDateObj.getTime() - predDateObj.getTime()) / (1000 * 60 * 60 * 24);
    const progress = Math.max(0, Math.min(1, daysSincePrediction / totalDays));
    
    // For this point in time, what's the probability of hitting each threshold?
    const meanReturn = selectedHorizon.mean_prediction * progress;
    const stdDev = selectedHorizon.std_dev * Math.sqrt(progress);
    
    const result: any = {
      date: point.date,
      daysSince: daysSincePrediction,
    };
    
    // Calculate P(return >= threshold) for each threshold
    activeThresholds.forEach((threshold) => {
      const prob = (1 - normalCDF(threshold, meanReturn, stdDev)) * 100;
      result[`threshold${threshold}`] = prob;
    });
    
    return result;
  });

  // Color mapping for thresholds
  const thresholdColors = [
    'hsl(142, 71%, 45%)',   // Green for low threshold
    'hsl(43, 96%, 56%)',    // Amber for medium
    'hsl(25, 95%, 53%)',    // Orange for high
    'hsl(0, 72%, 51%)',     // Red for very high
  ];

  return (
    <div className="space-y-4 animate-in fade-in slide-in-from-bottom-4 duration-700">
      {/* Chart Title and Controls */}
      <div className="flex items-center justify-between">
        <h4 className="text-sm font-semibold">
          {ticker} - Hit Probability Timeline
        </h4>
        <div className="flex gap-2 items-center">
          <span className="text-xs text-muted-foreground">Target Returns:</span>
          {[5, 10, 15, 20].map((threshold) => (
            <button
              key={threshold}
              onClick={() => {
                if (activeThresholds.includes(threshold)) {
                  setActiveThresholds(activeThresholds.filter(t => t !== threshold));
                } else {
                  setActiveThresholds([...activeThresholds, threshold].sort((a, b) => a - b));
                }
              }}
              className={`px-2 py-1 text-xs rounded transition-colors ${
                activeThresholds.includes(threshold)
                  ? 'bg-primary text-primary-foreground'
                  : 'bg-muted text-muted-foreground hover:bg-muted/80'
              }`}
            >
              +{threshold}%
            </button>
          ))}
        </div>
      </div>

      {/* Main Chart */}
      <div className="h-80 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData}>
            <defs>
              {activeThresholds.map((threshold, idx) => (
                <linearGradient key={threshold} id={`hitGradient${threshold}`} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor={thresholdColors[idx % thresholdColors.length]} stopOpacity={0.3} />
                  <stop offset="95%" stopColor={thresholdColors[idx % thresholdColors.length]} stopOpacity={0.1} />
                </linearGradient>
              ))}
            </defs>
            
            <CartesianGrid strokeDasharray="3 3" className="stroke-muted" opacity={0.3} />
            
            <XAxis 
              dataKey="date" 
              className="text-xs text-muted-foreground"
              tick={{ fontSize: 11 }}
              tickFormatter={(value) => {
                const date = new Date(value);
                return `${date.getMonth() + 1}/${date.getDate()}`;
              }}
            />
            
            <YAxis 
              className="text-xs text-muted-foreground"
              tick={{ fontSize: 11 }}
              domain={[0, 100]}
              tickFormatter={(value) => `${value}%`}
              label={{ value: 'Probability (%)', angle: -90, position: 'insideLeft', fontSize: 11 }}
            />
            
            <Tooltip
              contentStyle={{
                backgroundColor: 'hsl(var(--card))',
                border: '1px solid hsl(var(--border))',
                borderRadius: '8px',
                boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)',
                fontSize: '12px',
              }}
              labelFormatter={(value) => `Date: ${value}`}
              formatter={(value: number, name: string) => {
                const match = name.match(/threshold(\d+)/);
                if (match) {
                  return [`${value.toFixed(1)}%`, `P(return ≥ +${match[1]}%)`];
                }
                return [`${value.toFixed(1)}%`, name];
              }}
            />
            
            <Legend 
              wrapperStyle={{ fontSize: '12px' }}
              iconType="line"
              formatter={(value: string) => {
                const match = value.match(/threshold(\d+)/);
                if (match) {
                  return `+${match[1]}% target`;
                }
                return value;
              }}
            />

            {/* Reference lines for probability levels */}
            <ReferenceLine 
              y={50} 
              stroke="hsl(var(--muted-foreground))" 
              strokeDasharray="3 3" 
              strokeWidth={1}
              label={{ value: '50%', position: 'right', fontSize: 10 }}
            />
            
            {/* Lines for each threshold */}
            {activeThresholds.map((threshold, idx) => (
              <Line
                key={threshold}
                type="monotone"
                dataKey={`threshold${threshold}`}
                stroke={thresholdColors[idx % thresholdColors.length]}
                strokeWidth={3}
                dot={{ r: 4 }}
                name={`threshold${threshold}`}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>

      {/* Explanation Card */}
      <div className="rounded-lg border bg-muted/50 p-4">
        <h5 className="text-sm font-semibold mb-2">📊 How to Read This Chart</h5>
        <p className="text-xs text-muted-foreground">
          Each line shows the probability of the stock return <strong>meeting or exceeding</strong> that target by each date. 
          For example, if the green line (+5%) shows 70% on day 7, there's a 70% chance the stock will gain at least 5% by that day.
          Toggle target thresholds using the buttons above.
        </p>
      </div>
    </div>
  );
}
