import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { Timings } from '../../types/dashboard';

interface LatencyChartProps {
  timings: Timings;
}

export function LatencyChart({ timings }: LatencyChartProps) {
  const data = [
    { name: 'Orchestrator', value: timings.orchestrator_ms, color: 'hsl(var(--chart-1))' },
    { name: 'Fundamental', value: timings.fundamental_ms, color: 'hsl(var(--chart-2))' },
    { name: 'Sentiment', value: timings.sentiment_ms, color: 'hsl(var(--chart-3))' },
    { name: 'CIO', value: timings.cio_ms, color: 'hsl(var(--chart-4))' },
  ];

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data}>
          <CartesianGrid strokeDasharray="3 3" className="stroke-muted" />
          <XAxis 
            dataKey="name" 
            className="text-xs text-muted-foreground"
          />
          <YAxis 
            className="text-xs text-muted-foreground"
            label={{ value: 'Latency (ms)', angle: -90, position: 'insideLeft' }}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: 'hsl(var(--card))',
              border: '1px solid hsl(var(--border))',
              borderRadius: '6px',
            }}
            formatter={(value: number) => [`${value.toFixed(0)} ms`, 'Duration']}
          />
          <Bar dataKey="value" radius={[8, 8, 0, 0]}>
            {data.map((entry, index) => (
              <Cell key={`cell-${index}`} fill={entry.color} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
