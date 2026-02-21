import { ComposedChart, Line, Area, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend, ReferenceLine } from 'recharts';
import type { HorizonForecast } from '../../services/api';

interface ForecastPriceChartProps {
  ticker: string;
  predictionDate: string;
  startPrice: number | null;
  horizons: HorizonForecast[];
  priceData: Array<{ date: string; price: number }>;
}

/**
 * Forecast Price Chart Component
 * Shows predicted price range vs actual price in dollars
 */
export function ForecastPriceChart({
  ticker,
  predictionDate,
  startPrice,
  horizons,
  priceData,
}: ForecastPriceChartProps) {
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

  // Transform data for visualization - calculate actual prices
  const chartData = priceData.map((point) => {
    const dateObj = new Date(point.date);
    const predDateObj = new Date(predictionDate);
    const daysSincePrediction = (dateObj.getTime() - predDateObj.getTime()) / (1000 * 60 * 60 * 24);
    
    // Find the most appropriate horizon for this date
    let selectedHorizon = sortedHorizons[sortedHorizons.length - 1];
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
    
    // Convert percentage predictions to actual prices
    const predictedReturn = selectedHorizon.mean_prediction * progress / 100;
    const upperReturn = selectedHorizon.upper_band * progress / 100;
    const lowerReturn = selectedHorizon.lower_band * progress / 100;
    
    return {
      date: point.date,
      actualPrice: point.price,
      predictedPrice: startPrice * (1 + predictedReturn),
      upperPrice: startPrice * (1 + upperReturn),
      lowerPrice: startPrice * (1 + lowerReturn),
    };
  });

  return (
    <div className="space-y-4">
      {/* Chart Title */}
      <div className="flex items-center justify-between">
        <h4 className="text-sm font-semibold">
          {ticker} - Price Forecast (based on mean return) vs Actual
        </h4>
      </div>

      {/* Main Chart */}
      <div className="h-96 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={chartData}>
            <defs>
              <linearGradient id="priceBand" x1="0" y1="0" x2="0" y2="1">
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
              tickFormatter={(value) => `$${value.toFixed(2)}`}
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
                if (name === 'actualPrice') return [`$${value.toFixed(2)}`, 'Actual Price'];
                if (name === 'predictedPrice') return [`$${value.toFixed(2)}`, 'Predicted Price'];
                if (name === 'upperPrice') return [`$${value.toFixed(2)}`, 'Upper Band (+1σ)'];
                if (name === 'lowerPrice') return [`$${value.toFixed(2)}`, 'Lower Band (-1σ)'];
                return [`$${value.toFixed(2)}`, name];
              }}
            />
            
            <Legend 
              wrapperStyle={{ fontSize: '12px' }}
              iconType="line"
            />

            {/* Reference line at start price */}
            <ReferenceLine 
              y={startPrice} 
              stroke="hsl(var(--muted-foreground))" 
              strokeDasharray="3 3" 
              strokeWidth={1}
              label={{ value: 'Start', position: 'right', fontSize: 10 }}
            />
            
            {/* Confidence band area */}
            <Area
              type="monotone"
              dataKey="upperPrice"
              stroke="none"
              fill="url(#priceBand)"
              fillOpacity={1}
              isAnimationActive={false}
              legendType="none"
            />
            <Area
              type="monotone"
              dataKey="lowerPrice"
              stroke="none"
              fill="white"
              fillOpacity={1}
              isAnimationActive={false}
              legendType="none"
            />
            
            {/* Upper band line */}
            <Line
              type="monotone"
              dataKey="upperPrice"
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
              dataKey="lowerPrice"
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
              dataKey="predictedPrice"
              stroke="hsl(var(--primary))"
              strokeWidth={2.5}
              dot={false}
              name="Predicted Price"
              connectNulls
            />
            
            {/* Actual price line - drawn last to be on top */}
            <Line
              type="monotone"
              dataKey="actualPrice"
              stroke="hsl(var(--destructive))"
              strokeWidth={3}
              dot={{ fill: 'hsl(var(--destructive))', r: 3 }}
              name="Actual Price"
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
