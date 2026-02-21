import { TrendingUp, BarChart3, Info } from 'lucide-react';

interface EmptyChartStateProps {
  title?: string;
  description?: string;
  icon?: 'chart' | 'trending' | 'info';
}

/**
 * Beautiful empty state component for charts with illustrations
 */
export function EmptyChartState({
  title = 'No Data Available',
  description = 'Configure your parameters and click "Run Analysis" to see predictions',
  icon = 'chart',
}: EmptyChartStateProps) {
  const IconComponent = icon === 'trending' ? TrendingUp : icon === 'info' ? Info : BarChart3;
  
  return (
    <div className="flex flex-col items-center justify-center h-64 text-center p-8 animate-in fade-in duration-500">
      {/* Animated icon with gradient */}
      <div className="relative mb-4">
        <div className="absolute inset-0 rounded-full bg-gradient-to-br from-primary/20 to-primary/5 blur-xl animate-pulse" />
        <div className="relative rounded-full bg-gradient-to-br from-primary/10 to-primary/5 p-6 border border-primary/20">
          <IconComponent className="h-12 w-12 text-primary/60" strokeWidth={1.5} />
        </div>
      </div>
      
      {/* Text content */}
      <h3 className="text-lg font-semibold text-foreground/90 mb-2">
        {title}
      </h3>
      <p className="text-sm text-muted-foreground max-w-sm">
        {description}
      </p>
      
      {/* Decorative elements */}
      <div className="mt-6 flex gap-2">
        <div className="h-1 w-8 rounded-full bg-primary/20 animate-pulse" style={{ animationDelay: '0ms' }} />
        <div className="h-1 w-12 rounded-full bg-primary/30 animate-pulse" style={{ animationDelay: '150ms' }} />
        <div className="h-1 w-8 rounded-full bg-primary/20 animate-pulse" style={{ animationDelay: '300ms' }} />
      </div>
    </div>
  );
}
