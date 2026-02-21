import { TrendingUp, TrendingDown, Activity } from 'lucide-react';
import type { TimeHorizon } from '../../types/dashboard';

interface HorizonData {
  horizon: TimeHorizon;
  mean: number;
  stdDev: number;
  probPositive: number;
}

interface HorizonComparisonProps {
  data: HorizonData[];
}

export function HorizonComparison({ data }: HorizonComparisonProps) {
  const horizonLabels: Record<TimeHorizon, string> = {
    '1d': '1 Day',
    '7d': '1 Week',
    '14d': '2 Weeks',
    '30d': '1 Month'
  };
  
  const getReturnColor = (mean: number): string => {
    if (mean > 2) return 'text-success border-success/20 bg-success/5';
    if (mean > 0) return 'text-success/70 border-success/10 bg-success/5';
    if (mean > -2) return 'text-destructive/70 border-destructive/10 bg-destructive/5';
    return 'text-destructive border-destructive/20 bg-destructive/5';
  };
  
  const getReturnIcon = (mean: number) => {
    if (mean > 0.5) return TrendingUp;
    if (mean < -0.5) return TrendingDown;
    return Activity;
  };

  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      {data.map((item) => {
        const ReturnIcon = getReturnIcon(item.mean);
        const colorClass = getReturnColor(item.mean);
        
        return (
          <div 
            key={item.horizon} 
            className={`rounded-lg border-2 p-5 transition-all hover:shadow-lg ${colorClass}`}
          >
            {/* Horizon Label */}
            <div className="flex items-center justify-between mb-4">
              <div className="text-xs font-semibold uppercase tracking-wider opacity-70">
                {horizonLabels[item.horizon]}
              </div>
              <ReturnIcon className="h-4 w-4 opacity-50" />
            </div>
            
            {/* Mean Return - Hero Metric */}
            <div className="mb-4">
              <div className="text-xs opacity-60 mb-1">Expected Return</div>
              <div className="flex items-baseline gap-1">
                <span className="text-3xl font-bold tabular-nums">
                  {item.mean > 0 ? '+' : ''}{item.mean.toFixed(2)}
                </span>
                <span className="text-lg font-medium">%</span>
              </div>
            </div>
            
            {/* Volatility */}
            <div className="mb-3 pb-3 border-b border-current/10">
              <div className="flex items-center justify-between text-xs">
                <span className="opacity-60">Volatility (σ)</span>
                <span className="font-mono font-semibold">{item.stdDev.toFixed(2)}%</span>
              </div>
            </div>
            
            {/* Probability */}
            <div className="flex items-center justify-between">
              <span className="text-xs opacity-60">P(Positive)</span>
              <div className="flex items-center gap-2">
                <div className="w-16 h-1.5 bg-current/10 rounded-full overflow-hidden">
                  <div 
                    className="h-full bg-current/60 rounded-full transition-all"
                    style={{ width: `${item.probPositive * 100}%` }}
                  />
                </div>
                <span className="text-sm font-bold tabular-nums">
                  {(item.probPositive * 100).toFixed(0)}%
                </span>
              </div>
            </div>
            
            {/* Sharpe Ratio Indicator (Return / Volatility) */}
            <div className="mt-3 pt-3 border-t border-current/10">
              <div className="flex items-center justify-between text-xs">
                <span className="opacity-60">Return/Risk</span>
                <span className="font-mono font-semibold">
                  {item.stdDev > 0 ? (item.mean / item.stdDev).toFixed(2) : 'N/A'}
                </span>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
