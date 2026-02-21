import { useSyncExternalStore } from "react";
import { Header } from "../../components/layout/Header";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "../../components/ui/card";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "../../components/ui/tabs";
import { Skeleton } from "../../components/ui/skeleton";
import { type IndividualAgentResponse } from "../../services/api";
import {
  getAgentLabState,
  getAgentProgressInfo,
  subscribe,
  runAgent,
  clearResults,
  dismissError,
  setAgentType,
  type AgentType,
} from "../../services/agentLabStore";
import {
  FlaskConical,
  MessageSquare,
  AlertCircle,
  Loader2,
} from "lucide-react";
import { QueryBuilder } from "../playground/QueryBuilder";
import type { TimeHorizon, QueryState } from "../../types/dashboard";

// Helper function to strip markdown formatting from text
function stripMarkdown(text: string): string {
  return text
    .replace(/\*\*([^*]+)\*\*/g, "$1") // **bold**
    .replace(/\*([^*]+)\*/g, "$1") // *italic*
    .replace(/__([^_]+)__/g, "$1") // __bold__
    .replace(/_([^_]+)_/g, "$1") // _italic_
    .replace(/`([^`]+)`/g, "$1") // `code`
    .replace(/^#+\s*/gm, "") // # headers
    .replace(/^[-*]\s+/gm, "• ") // - or * list items to bullet
    .replace(/\\\$/g, "$$") // \$ escaped dollar sign (use $$ to escape in replace)
    .replace(/\$\\approx\$/g, "≈") // $\approx$ to ≈
    .replace(/\$\\times\$/g, "×") // $\times$ to ×
    .replace(/\$\\div\$/g, "÷") // $\div$ to ÷
    .replace(/\$\\ge\$/g, "≥") // $\ge$ to ≥
    .replace(/\$\\le\$/g, "≤") // $\le$ to ≤
    .replace(/\$\\geq\$/g, "≥") // $\geq$ to ≥
    .replace(/\$\\leq\$/g, "≤") // $\leq$ to ≤
    .replace(/\\ge(?![a-z])/g, "≥") // \ge to ≥ (not followed by letter)
    .replace(/\\le(?![a-z])/g, "≤") // \le to ≤ (not followed by letter)
    .replace(/\\geq/g, "≥") // \geq to ≥
    .replace(/\\leq/g, "≤") // \leq to ≤
    .replace(/\\approx/g, "≈") // \approx to ≈
    .replace(/\\times/g, "×") // \times to ×
    .replace(/\\div/g, "÷") // \div to ÷
    .replace(/\$(\d+(?:\.\d+)?)\$/g, "$$$1") // $123.45$ currency - keep $ sign
    .replace(/\$([^$]+)\$/g, "$1"); // $inline math$ - extract content
}

function AgentProgressIndicator() {
  const progressInfo = useSyncExternalStore(subscribe, getAgentProgressInfo);

  if (!progressInfo.message) return null;

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3">
        <Loader2 className="h-5 w-5 animate-spin text-primary" />
        <span className="font-medium text-foreground">
          {progressInfo.message}
        </span>
      </div>
      {progressInfo.subMessage && (
        <p className="text-sm text-muted-foreground pl-8">
          {progressInfo.subMessage}
        </p>
      )}
    </div>
  );
}

export function AgentExplorer() {
  // Subscribe to the global agent lab store
  const agentLabState = useSyncExternalStore(subscribe, getAgentLabState);
  const { isLoading, response, error, queryState, agentType } = agentLabState;

  const handleAgentChange = (newAgentType: string) => {
    setAgentType(newAgentType as AgentType);
  };

  const handleRunAgent = async (
    ticker: string,
    horizon: TimeHorizon,
    query: string,
    threshold?: number,
    model?: string,
    analysisDate?: string
  ) => {
    const newQueryState: QueryState = {
      ticker,
      horizon,
      threshold,
      model,
      analysisDate,
    };
    await runAgent(ticker, query, newQueryState, agentType, model);
  };

  const handleClearResults = () => {
    clearResults();
  };

  const handleDismissError = () => {
    dismissError();
  };

  return (
    <div className="flex h-full flex-col">
      <Header
        title="Agent Lab"
        description="Test individual agents independently"
      />

      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-7xl">
          {/* Agent Selector */}
          <div className="mb-6">
            <Tabs value={agentType} onValueChange={handleAgentChange}>
              <TabsList className="grid w-full max-w-md grid-cols-2">
                <TabsTrigger
                  value="fundamental"
                  className="flex items-center gap-2"
                >
                  <FlaskConical className="h-4 w-4" />
                  Fundamental Agent
                </TabsTrigger>
                <TabsTrigger
                  value="sentiment"
                  className="flex items-center gap-2"
                >
                  <MessageSquare className="h-4 w-4" />
                  Sentiment Agent
                </TabsTrigger>
              </TabsList>
            </Tabs>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Left Column: Query Builder */}
            <div>
              <QueryBuilder
                onRunAnalysis={handleRunAgent}
                isLoading={isLoading}
                initialQueryState={queryState}
              />
            </div>

            {/* Right Column: Results */}
            <div>
              {error ? (
                <div className="rounded-lg border border-destructive bg-destructive/10 p-6">
                  <div className="flex items-start gap-3">
                    <AlertCircle className="h-5 w-5 text-destructive mt-0.5" />
                    <div className="flex-1">
                      <h3 className="font-semibold text-destructive mb-2">
                        Agent Failed
                      </h3>
                      <p className="text-sm text-muted-foreground mb-4">
                        {error}
                      </p>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={handleDismissError}
                      >
                        Dismiss
                      </Button>
                    </div>
                  </div>
                </div>
              ) : isLoading ? (
                <LoadingSkeleton />
              ) : response ? (
                <div className="space-y-4">
                  <ResultsDisplay result={response} agentType={agentType} />
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={handleClearResults}
                    className="w-full"
                  >
                    Clear Results
                  </Button>
                </div>
              ) : (
                <div className="flex h-full min-h-96 items-center justify-center rounded-lg border border-dashed bg-card/50">
                  <div className="text-center p-6">
                    <p className="text-muted-foreground">
                      Configure your query and click "Run Analysis" to test the{" "}
                      {agentType} agent
                    </p>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

// Loading Skeleton Component
function LoadingSkeleton() {
  return (
    <div className="space-y-4 rounded-lg border bg-card p-6">
      <AgentProgressIndicator />
      <div className="pt-2 space-y-3">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-16 w-full" />
      </div>
    </div>
  );
}

// Results Display Component
function ResultsDisplay({
  result,
  agentType,
}: {
  result: IndividualAgentResponse;
  agentType: AgentType;
}) {
  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <CardTitle className="flex items-center gap-2">
            {agentType === "fundamental" ? (
              <>
                <FlaskConical className="h-5 w-5" /> Fundamental Analysis
              </>
            ) : (
              <>
                <MessageSquare className="h-5 w-5" /> Sentiment Analysis
              </>
            )}
          </CardTitle>
          <Badge variant="outline">{result.ticker}</Badge>
        </div>
        <CardDescription>
          Execution time: {result.execution_time.toFixed(2)}s
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Analysis Text */}
        <div>
          <h4 className="mb-2 text-sm font-semibold">Analysis</h4>
          <div className="whitespace-pre-line rounded-md bg-muted p-4 text-sm leading-relaxed text-muted-foreground">
            {stripMarkdown(result.analysis)}
          </div>
        </div>

        {/* Probability Events */}
        {result.output && result.output.length > 0 && (
          <div>
            <h4 className="mb-2 text-sm font-semibold">
              Probability Estimates
            </h4>
            <div className="space-y-2">
              {result.output.map((prob, idx) => (
                <div
                  key={idx}
                  className="flex items-center justify-between rounded-md border p-3"
                >
                  <span className="text-sm font-medium">{prob.event}</span>
                  <Badge variant="default" className="text-base">
                    {(prob.probability * 100).toFixed(1)}%
                  </Badge>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Data Sources */}
        <div>
          <h4 className="mb-2 text-sm font-semibold">Data Sources</h4>
          <div className="flex flex-wrap gap-2">
            {result.sources_used &&
              Object.entries(result.sources_used).map(([source, count]) => (
                <Badge key={source} variant="secondary">
                  {source}: {count}
                </Badge>
              ))}
            {result.sources_breakdown && (
              <>
                {result.sources_breakdown.twitter > 0 && (
                  <Badge variant="secondary">
                    Twitter: {result.sources_breakdown.twitter}
                  </Badge>
                )}
                {result.sources_breakdown.reddit > 0 && (
                  <Badge variant="secondary">
                    Reddit: {result.sources_breakdown.reddit}
                  </Badge>
                )}
              </>
            )}
            {!result.sources_used && !result.sources_breakdown && (
              <span className="text-sm text-muted-foreground">
                {result.fetched_data_keys.length} sources fetched
              </span>
            )}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
