/**
 * Chart-specific skeleton loader that matches actual chart shapes
 */
export function ChartSkeleton({ type = 'line' }: { type?: 'line' | 'area' | 'distribution' }) {
  return (
    <div className="h-64 w-full p-4 animate-pulse">
      {/* Y-axis labels */}
      <div className="flex h-full gap-3">
        <div className="flex flex-col justify-between py-2">
          {[...Array(5)].map((_, i) => (
            <div key={i} className="h-2 w-8 rounded bg-muted" />
          ))}
        </div>
        
        {/* Chart area */}
        <div className="flex-1 flex flex-col">
          <div className="flex-1 flex items-end gap-1 border-l border-b border-muted px-2 pb-2">
            {type === 'distribution' ? (
              // Bell curve shape
              <>
                {[10, 20, 35, 50, 70, 85, 95, 100, 95, 85, 70, 50, 35, 20, 10].map((height, i) => (
                  <div
                    key={i}
                    className="flex-1 rounded-t bg-gradient-to-t from-muted to-muted/50"
                    style={{ height: `${height}%` }}
                  />
                ))}
              </>
            ) : type === 'area' ? (
              // Area chart shape
              <>
                {[30, 40, 35, 50, 55, 60, 70, 65, 75, 80, 70, 60].map((height, i) => (
                  <div
                    key={i}
                    className="flex-1 rounded-t bg-gradient-to-t from-muted to-muted/50"
                    style={{ height: `${height}%` }}
                  />
                ))}
              </>
            ) : (
              // Line chart bars
              <>
                {[40, 60, 50, 70, 65, 80, 75, 85, 70, 60, 50, 40].map((height, i) => (
                  <div
                    key={i}
                    className="flex-1 bg-muted rounded-t"
                    style={{ height: `${height}%` }}
                  />
                ))}
              </>
            )}
          </div>
          
          {/* X-axis labels */}
          <div className="flex justify-between mt-2 px-2">
            {[...Array(6)].map((_, i) => (
              <div key={i} className="h-2 w-12 rounded bg-muted" />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
