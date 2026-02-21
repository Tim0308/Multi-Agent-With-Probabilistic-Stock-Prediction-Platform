import { Cell, Pie, PieChart, ResponsiveContainer } from 'recharts';

interface ProbabilityGaugeProps {
  value: number; // 0 to 1
  label?: string;
  size?: number;
}

export function ProbabilityGauge({ value, label, size = 200 }: ProbabilityGaugeProps) {
  const percentage = Math.round(value * 100);
  
  // Determine color based on value
  let color = 'hsl(var(--muted-foreground))';
  if (value >= 0.7) color = 'hsl(var(--success))';
  else if (value >= 0.5) color = 'hsl(var(--primary))';
  else if (value >= 0.3) color = 'hsl(var(--chart-4))';
  else color = 'hsl(var(--destructive))';

  const data = [
    { name: 'value', value: percentage },
    { name: 'empty', value: 100 - percentage },
  ];

  return (
    <div className="flex flex-col items-center" style={{ width: size, height: size }}>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie
            data={data}
            cx="50%"
            cy="50%"
            startAngle={90}
            endAngle={-270}
            innerRadius="70%"
            outerRadius="90%"
            paddingAngle={0}
            dataKey="value"
          >
            <Cell fill={color} />
            <Cell fill="hsl(var(--muted))" />
          </Pie>
        </PieChart>
      </ResponsiveContainer>
      <div className="absolute inset-0 flex flex-col items-center justify-center" style={{ width: size, height: size }}>
        <div className="text-3xl font-bold" style={{ color }}>{percentage}%</div>
        {label && <div className="text-xs text-muted-foreground mt-1">{label}</div>}
      </div>
    </div>
  );
}
