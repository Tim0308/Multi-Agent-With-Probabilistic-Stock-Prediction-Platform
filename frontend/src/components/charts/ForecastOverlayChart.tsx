import { ComposedChart, Line, Area, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend, ReferenceLine } from 'recharts';
import type { HorizonForecast } from '../../services/api';

interface ForecastOverlayChartProps {
  ticker: string;
  predictionDate: string;
  startPrice: number | null;
  horizons: HorizonForecast[];
  priceData: Array<{ date: string; price: number }>;
}

/**
 * Forecast Overlay Chart Component - Simplified Multi-Horizon
 * Shows single prediction line combining all horizons with 1σ confidence bands and actual price
 */
export function ForecastOverlayChart({
  ticker,
  predictionDate,
  startPrice,
  horizons,
  priceData,
}: ForecastOverlayChartProps) {
  // Safety checks
  if (!horizons || horizons.length === 0 || !priceData || priceData.length === 0) {
    return (
      <div className="flex h-64 items-center justify-center text-muted-foreground">
        <p>No forecast data available</p>
      </div>
    );
  }

  // Sort horizons by days for easier lookup
  const sortedHorizons = [...horizons].sort((a, b) => a.days - b.days);

  // Transform data for visualization
  const chartData = priceData.map((point) => {
    const priceChange = startPrice ? ((point.price - startPrice) / startPrice) * 100 : 0;
    
    const dateObj = new Date(point.date);
    const predDateObj = new Date(predictionDate);
    const daysSincePrediction = (dateObj.getTime() - predDateObj.getTime()) / (1000 * 60 * 60 * 24);
    
    // Find the most appropriate horizon for this date
    let selectedHorizon = sortedHorizons[sortedHorizons.length - 1]; // default to longest
    for (const h of sortedHorizons) {
      if (daysSincePrediction <= h.days) {
        selectedHorizon = h;
        break;
      }
    }
    
    // Calculate progress (0 to 1) for the selected horizon
    const endDateObj = new Date(selectedHorizon.end_date);
    const totalDays = (endDateObj.getTime() - predDateObj.getTime()) / (1000 * 60 * 60 * 24);
    const progress = Math.max(0, Math.min(1, daysSincePrediction / totalDays));
    
    return {
      date: point.date,
      price: point.price,
      priceChange,
      prediction: selectedHorizon.mean_prediction * progress,
      upperBand: selectedHorizon.upper_band * progress,
      lowerBand: selectedHorizon.lower_band * progress,
      horizonUsed: selectedHorizon.horizon,
    };
  });

  // Calculate summary stats from all horizons
  const allWithinBand = horizons.filter(h => h.within_band).length;
  const totalWithActual = horizons.filter(h => h.actual_return !== null).length;

  return (
    <div className="space-y-4">
      {/* Chart Title */}
      <div className="flex items-center justify-between">
        <h4 className="text-sm font-semibold">
          {ticker} - Forecast vs Actual (1σ Bands)
        </h4>
        {totalWithActual > 0 && (
          <div className="text-xs text-muted-foreground">
            Accuracy: {allWithinBand}/{totalWithActual} horizons within bands
          </div>
        )}
      </div>

      {/* Main Chart */}
      <div className="h-96 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={chartData}>
            <defs>
              <linearGradient id="confidenceBand" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="hsl(var(--primary))" stopOpacity={0.15} />
                <stop offset="95%" stopColor="hsl(var(--primary))" stopOpacity={0.05} />
              </linearGradient>
            </defs>
            
            <CartesianGrid strokeDasharray="3 3" className="stroke-muted" />
            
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
              tickFormatter={(value) => `${value >= 0 ? '+' : ''}${value.toFixed(1)}%`}
            />
            
            <Tooltip
              contentStyle={{
                backgroundColor: 'hsl(var(--card))',
                border: '1px solid hsl(var(--border))',
                borderRadius: '6px',
                fontSize: '12px',
              }}
              labelFormatter={(value) => `Date: ${value}`}
              formatter={(value: number, name: string) => {
                if (name === 'priceChange') return [`${value >= 0 ? '+' : ''}${value.toFixed(2)}%`, 'Actual'];
                if (name === 'prediction') return [`${value >= 0 ? '+' : ''}${value.toFixed(2)}%`, 'Prediction'];
                if (name === 'upperBand') return [`${value >= 0 ? '+' : ''}${value.toFixed(2)}%`, 'Upper Band (+1σ)'];
                if (name === 'lowerBand') return [`${value >= 0 ? '+' : ''}${value.toFixed(2)}%`, 'Lower Band (-1σ)'];
                return [value.toFixed(2), name];
              }}
            />
            
            <Legend 
              wrapperStyle={{ fontSize: '12px' }}
              iconType="line"
            />

            {/* Reference line at 0% */}
            <ReferenceLine y={0} stroke="hsl(var(--muted-foreground))" strokeDasharray="3 3" strokeWidth={1} />
            
            {/* Confidence band area */}
            <Area
              type="monotone"
              dataKey="upperBand"
              stroke="none"
              fill="url(#confidenceBand)"
              fillOpacity={1}
              isAnimationActive={false}
              legendType="none"
            />
            <Area
              type="monotone"
              dataKey="lowerBand"
              stroke="none"
              fill="white"
              fillOpacity={1}
              isAnimationActive={false}
              legendType="none"
            />
            
            {/* Upper band line */}
            <Line
              type="monotone"
              dataKey="upperBand"
              stroke="hsl(var(--primary))"
              strokeWidth={1.5}
              strokeDasharray="5 5"
              dot={false}
              name="Upper Band (+1σ)"
              connectNulls
            />
            
            {/* Lower band line */}
            <Line
              type="monotone"
              dataKey="lowerBand"
              stroke="hsl(var(--primary))"
              strokeWidth={1.5}
              strokeDasharray="5 5"
              dot={false}
              name="Lower Band (-1σ)"
              connectNulls
            />
            
            {/* Mean prediction line */}
            <Line
              type="monotone"
              dataKey="prediction"
              stroke="hsl(var(--primary))"
              strokeWidth={2.5}
              dot={false}
              name="Prediction"
              connectNulls
            />
            
            {/* Actual price change line - drawn last to be on top */}
            <Line
              type="monotone"
              dataKey="priceChange"
              stroke="hsl(var(--destructive))"
              strokeWidth={3}
              dot={{ fill: 'hsl(var(--destructive))', r: 3 }}
              name="Actual"
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {/* Horizon Summary Cards */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {horizons.map((h) => (
          <div 
            key={h.horizon} 
            className={`rounded-md border p-3 ${h.within_band ? 'border-success/30 bg-success/5' : h.actual_return !== null ? 'border-destructive/30 bg-destructive/5' : ''}`}
          >
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-semibold text-primary">
                {h.horizon.toUpperCase()}
              </span>
              {h.within_band !== null && (
                <span className={`text-xs font-bold ${h.within_band ? 'text-success' : 'text-destructive'}`}>
                  {h.within_band ? '✓' : '✗'}
                </span>
              )}
            </div>
            <div className="space-y-1 text-xs">
              <div>
                <span className="text-muted-foreground">Pred: </span>
                <span className="font-semibold">
                  {h.mean_prediction >= 0 ? '+' : ''}{h.mean_prediction.toFixed(2)}%
                </span>
              </div>
              {h.actual_return !== null && (
                <div>
                  <span className="text-muted-foreground">Actual: </span>
                  <span className={`font-semibold ${h.actual_return >= 0 ? 'text-success' : 'text-destructive'}`}>
                    {h.actual_return >= 0 ? '+' : ''}{h.actual_return.toFixed(2)}%
                  </span>
                </div>
              )}
              <div className="text-muted-foreground text-[10px]">
                Band: [{h.lower_band.toFixed(1)}%, {h.upper_band.toFixed(1)}%]
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
