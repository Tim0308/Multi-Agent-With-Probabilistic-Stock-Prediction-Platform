import { useMemo } from 'react';
import { Header } from '../../components/layout/Header';
import { Card, CardContent, CardHeader, CardTitle } from '../../components/ui/card';
import { Badge } from '../../components/ui/badge';
import { LatencyChart } from '../../components/charts/LatencyChart';
import { generateMockAnalysisResponse, generateMockSystemHealth, generateMockUsageMetrics } from '../../utils/mockData';
import { CheckCircle2, AlertCircle, XCircle } from 'lucide-react';

export function SystemMonitor() {
  const mockResponse = useMemo(() => generateMockAnalysisResponse('NVDA', '14d', 'Test query'), []);
  const systemHealth = useMemo(() => generateMockSystemHealth(), []);
  const usageMetrics = useMemo(() => generateMockUsageMetrics(), []);

  const getStatusIcon = (status: 'healthy' | 'degraded' | 'down') => {
    switch (status) {
      case 'healthy':
        return <CheckCircle2 className="h-5 w-5 text-success" />;
      case 'degraded':
        return <AlertCircle className="h-5 w-5 text-chart-4" />;
      case 'down':
        return <XCircle className="h-5 w-5 text-destructive" />;
    }
  };

  const getStatusBadge = (status: 'healthy' | 'degraded' | 'down') => {
    switch (status) {
      case 'healthy':
        return <Badge variant="success">Healthy</Badge>;
      case 'degraded':
        return <Badge className="bg-chart-4 text-white border-chart-4">Degraded</Badge>;
      case 'down':
        return <Badge variant="destructive">Down</Badge>;
    }
  };

  return (
    <div className="flex h-full flex-col">
      <Header 
        title="System Monitor" 
        description="Health and performance metrics"
      />
      
      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-6xl space-y-6">
          {/* Agent Status */}
          <Card>
            <CardHeader>
              <CardTitle>Agent Status</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
                <div className="flex items-center justify-between rounded-md border p-4">
                  <div className="flex items-center gap-3">
                    {getStatusIcon(systemHealth.orchestrator)}
                    <span className="font-medium">Orchestrator</span>
                  </div>
                  {getStatusBadge(systemHealth.orchestrator)}
                </div>

                <div className="flex items-center justify-between rounded-md border p-4">
                  <div className="flex items-center gap-3">
                    {getStatusIcon(systemHealth.fundamental_agent)}
                    <span className="font-medium">Fundamental Agent</span>
                  </div>
                  {getStatusBadge(systemHealth.fundamental_agent)}
                </div>

                <div className="flex items-center justify-between rounded-md border p-4">
                  <div className="flex items-center gap-3">
                    {getStatusIcon(systemHealth.sentiment_agent)}
                    <span className="font-medium">Sentiment Agent</span>
                  </div>
                  {getStatusBadge(systemHealth.sentiment_agent)}
                </div>

                <div className="flex items-center justify-between rounded-md border p-4">
                  <div className="flex items-center gap-3">
                    {getStatusIcon(systemHealth.cio_agent)}
                    <span className="font-medium">CIO Agent</span>
                  </div>
                  {getStatusBadge(systemHealth.cio_agent)}
                </div>

                <div className="flex items-center justify-between rounded-md border p-4">
                  <div className="flex items-center gap-3">
                    {getStatusIcon(systemHealth.ml_baseline)}
                    <span className="font-medium">LSTM Baseline</span>
                  </div>
                  {getStatusBadge(systemHealth.ml_baseline)}
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Pipeline Latency */}
          <Card>
            <CardHeader>
              <CardTitle>Pipeline Latency</CardTitle>
              <p className="text-sm text-muted-foreground">Duration of each pipeline step</p>
            </CardHeader>
            <CardContent>
              <LatencyChart timings={mockResponse.timings} />
              
              <div className="mt-4 grid grid-cols-5 gap-4 text-center">
                <div className="rounded-md bg-muted p-3">
                  <div className="text-xs text-muted-foreground">Orchestrator</div>
                  <div className="text-lg font-bold">{mockResponse.timings.orchestrator_ms.toFixed(0)}ms</div>
                </div>
                <div className="rounded-md bg-muted p-3">
                  <div className="text-xs text-muted-foreground">Fundamental</div>
                  <div className="text-lg font-bold">{mockResponse.timings.fundamental_ms.toFixed(0)}ms</div>
                </div>
                <div className="rounded-md bg-muted p-3">
                  <div className="text-xs text-muted-foreground">Sentiment</div>
                  <div className="text-lg font-bold">{mockResponse.timings.sentiment_ms.toFixed(0)}ms</div>
                </div>
                <div className="rounded-md bg-muted p-3">
                  <div className="text-xs text-muted-foreground">CIO</div>
                  <div className="text-lg font-bold">{mockResponse.timings.cio_ms.toFixed(0)}ms</div>
                </div>
                <div className="rounded-md bg-primary/10 p-3">
                  <div className="text-xs text-muted-foreground">Total</div>
                  <div className="text-lg font-bold text-primary">{mockResponse.timings.total_ms.toFixed(0)}ms</div>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Usage Metrics */}
          <Card>
            <CardHeader>
              <CardTitle>Usage Metrics</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
                <div>
                  <h4 className="mb-4 text-sm font-semibold">Queries (Last 24h)</h4>
                  <div className="text-center rounded-md bg-muted p-6">
                    <div className="text-4xl font-bold text-primary">{usageMetrics.queries_24h}</div>
                    <div className="mt-1 text-sm text-muted-foreground">Total Analyses</div>
                  </div>
                </div>

                <div>
                  <h4 className="mb-4 text-sm font-semibold">Top Analyzed Tickers</h4>
                  <div className="space-y-2">
                    {usageMetrics.top_tickers.map((item, idx) => (
                      <div key={item.ticker} className="flex items-center justify-between rounded-md border p-3">
                        <div className="flex items-center gap-3">
                          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-primary text-xs text-primary-foreground">
                            {idx + 1}
                          </span>
                          <span className="font-mono font-medium">{item.ticker}</span>
                        </div>
                        <Badge variant="outline">{item.count} queries</Badge>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
