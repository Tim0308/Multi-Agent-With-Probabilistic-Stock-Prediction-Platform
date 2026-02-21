import { Area, AreaChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { AnimatedNumber } from '../ui/animated-number';
import { getValueColorClass } from '../../utils/financial-colors';

interface DistributionChartProps {
  mean: number;
  stdDev: number;
  threshold?: number;
  thresholdLabel?: string;
}

/**
 * Generates normal distribution data points
 */
function generateNormalDistribution(mean: number, stdDev: number): Array<{ x: number; y: number }> {
  const data = [];
  const min = mean - 4 * stdDev;
  const max = mean + 4 * stdDev;
  const step = (max - min) / 100;

  for (let x = min; x <= max; x += step) {
    const exponent = -Math.pow(x - mean, 2) / (2 * Math.pow(stdDev, 2));
    const y = (1 / (stdDev * Math.sqrt(2 * Math.PI))) * Math.exp(exponent);
    data.push({ x, y });
  }

  return data;
}

/**
 * Calculate cumulative probability for a normal distribution
 * P(X <= x) using the error function approximation
 */
function normalCDF(x: number, mean: number, stdDev: number): number {
  const z = (x - mean) / stdDev;
  
  // Abramowitz and Stegun approximation for CDF
  const t = 1 / (1 + 0.2316419 * Math.abs(z));
  const d = 0.3989423 * Math.exp(-z * z / 2);
  const prob = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
  
  return z > 0 ? 1 - prob : prob;
}

export function DistributionChart({ mean, stdDev, threshold }: DistributionChartProps) {
  const data = generateNormalDistribution(mean, stdDev);

  // Calculate probabilities for key points
  const meanProb = normalCDF(mean, mean, stdDev); // Should be ~50%
  const plusOneSigma = mean + stdDev;
  const minusOneSigma = mean - stdDev;
  const plusOneSigmaProb = normalCDF(plusOneSigma, mean, stdDev); // Should be ~84%
  const minusOneSigmaProb = normalCDF(minusOneSigma, mean, stdDev); // Should be ~16%
  
  // Calculate probability of exceeding threshold
  const thresholdProb = threshold !== undefined 
    ? (1 - normalCDF(threshold, mean, stdDev)) * 100 
    : null;

  return (
    <div className="space-y-4 animate-in fade-in slide-in-from-bottom-4 duration-700">
      {/* Threshold Probability Display */}
      {threshold !== undefined && thresholdProb !== null && (
        <div className="rounded-lg border border-purple-500/30 bg-gradient-to-br from-purple-500/10 to-purple-500/5 p-4 text-center shadow-sm animate-in fade-in slide-in-from-top-2 duration-500">
          <div className="text-sm text-muted-foreground mb-1">
            Probability of return exceeding {threshold >= 0 ? '+' : ''}{threshold.toFixed(1)}%
          </div>
          <div className="text-3xl font-bold text-purple-600 dark:text-purple-400">
            <AnimatedNumber value={thresholdProb} decimals={1} suffix="%" duration={1200} />
          </div>
        </div>
      )}

      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data}>
            <defs>
              <linearGradient id="colorDist" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="hsl(var(--primary))" stopOpacity={0.3} />
                <stop offset="95%" stopColor="hsl(var(--primary))" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" className="stroke-muted" />
            <XAxis 
              dataKey="x" 
              type="number" 
              domain={['dataMin', 'dataMax']}
              tickFormatter={(value) => `${value.toFixed(1)}%`}
              className="text-xs text-muted-foreground"
              tick={{ fontSize: 10 }}
              label={{ value: 'Return (%)', position: 'insideBottom', offset: -5, fontSize: 9 }}
            />
            <YAxis 
              className="text-xs text-muted-foreground"
              tick={{ fontSize: 10 }}
              tickFormatter={(value) => value.toFixed(3)}
              label={{ value: 'Probability Density', angle: -90, position: 'insideLeft', fontSize: 9 }}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: 'hsl(var(--card))',
                border: '1px solid hsl(var(--border))',
                borderRadius: '8px',
                boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)',
              }}
              labelFormatter={(value) => `Return: ${Number(value).toFixed(2)}%`}
              formatter={(value: number) => [value.toFixed(4), 'Probability Density']}
            />
            
            {/* Threshold line (purple) */}
            {threshold !== undefined && (
              <ReferenceLine 
                x={threshold} 
                stroke="hsl(280, 70%, 50%)" 
                strokeWidth={2.5}
                strokeDasharray="5 5"
                label={{ 
                  value: `Threshold: ${threshold >= 0 ? '+' : ''}${threshold.toFixed(1)}%`, 
                  position: 'top', 
                  fill: 'hsl(280, 70%, 50%)',
                  fontSize: 11,
                  fontWeight: 600
                }}
              />
            )}
            
            {/* -1σ line */}
            <ReferenceLine 
              x={minusOneSigma} 
              stroke="hsl(var(--chart-2))" 
              strokeWidth={2}
              strokeDasharray="3 3"
              label={{ 
                value: `-1σ: ${minusOneSigma.toFixed(1)}%`, 
                position: 'top', 
                fill: 'hsl(var(--chart-2))',
                fontSize: 11
              }}
            />
            
            {/* Mean line */}
            <ReferenceLine 
              x={mean} 
              stroke="hsl(var(--primary))" 
              strokeWidth={2}
              label={{ 
                value: `Mean: ${mean.toFixed(2)}%`, 
                position: 'top', 
                fill: 'hsl(var(--primary))',
                fontSize: 11
              }}
            />
            
            {/* +1σ line */}
            <ReferenceLine 
              x={plusOneSigma} 
              stroke="hsl(var(--chart-3))" 
              strokeWidth={2}
              strokeDasharray="3 3"
              label={{ 
                value: `+1σ: ${plusOneSigma.toFixed(1)}%`, 
                position: 'top', 
                fill: 'hsl(var(--chart-3))',
                fontSize: 11
              }}
            />
            
            <Area 
              type="monotone" 
              dataKey="y" 
              stroke="hsl(var(--primary))" 
              strokeWidth={2}
              fill="url(#colorDist)" 
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>

      {/* Statistics Cards with animations */}
      <div className="grid grid-cols-3 gap-3 animate-in fade-in slide-in-from-bottom-2 duration-700 delay-200">
        <div className="rounded-lg border border-teal-500/30 bg-gradient-to-br from-teal-500/10 to-teal-500/5 p-3 text-center shadow-sm transition-all hover:shadow-md hover:border-teal-500/50">
          <div className="text-xs font-medium text-muted-foreground mb-1">-1 Std Dev</div>
          <div className={`text-lg font-bold ${getValueColorClass(minusOneSigma)}`}>
            <AnimatedNumber value={minusOneSigma} decimals={2} suffix="%" duration={1000} />
          </div>
          <div className="text-xs text-muted-foreground mt-1">
            P(X ≤ -1σ): <AnimatedNumber value={minusOneSigmaProb * 100} decimals={1} suffix="%" duration={1000} />
          </div>
        </div>

        <div className="rounded-lg border border-primary/30 bg-gradient-to-br from-primary/10 to-primary/5 p-3 text-center shadow-sm transition-all hover:shadow-md hover:border-primary/50">
          <div className="text-xs font-medium text-muted-foreground mb-1">Mean Return</div>
          <div className={`text-lg font-bold ${getValueColorClass(mean)}`}>
            <AnimatedNumber 
              value={mean} 
              decimals={2} 
              prefix={mean >= 0 ? '+' : ''} 
              suffix="%" 
              duration={1000} 
            />
          </div>
          <div className="text-xs text-muted-foreground mt-1">
            P(X ≤ μ): <AnimatedNumber value={meanProb * 100} decimals={1} suffix="%" duration={1000} />
          </div>
        </div>

        <div className="rounded-lg border border-amber-500/30 bg-gradient-to-br from-amber-500/10 to-amber-500/5 p-3 text-center shadow-sm transition-all hover:shadow-md hover:border-amber-500/50">
          <div className="text-xs font-medium text-muted-foreground mb-1">+1 Std Dev</div>
          <div className={`text-lg font-bold ${getValueColorClass(plusOneSigma)}`}>
            <AnimatedNumber value={plusOneSigma} decimals={2} suffix="%" duration={1000} />
          </div>
          <div className="text-xs text-muted-foreground mt-1">
            P(X ≤ +1σ): <AnimatedNumber value={plusOneSigmaProb * 100} decimals={1} suffix="%" duration={1000} />
          </div>
        </div>
      </div>
    </div>
  );
}
