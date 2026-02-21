import { useSyncExternalStore } from "react";
import { Header } from "../../components/layout/Header";
import { QueryBuilder } from "./QueryBuilder";
import { DecisionPanel } from "./DecisionPanel";
import { MLBaselineCard, FundamentalCard, SentimentCard } from "./AgentsPanel";
import { Skeleton } from "../../components/ui/skeleton";
import { Button } from "../../components/ui/button";
import {
  getAnalysisState,
  subscribe,
  runAnalysis,
  clearResults,
  dismissError,
  getProgressInfo,
} from "../../services/analysisStore";
import type { TimeHorizon, QueryState } from "../../types/dashboard";
import { AlertCircle, Loader2 } from "lucide-react";

function ProgressIndicator() {
  const progressInfo = useSyncExternalStore(subscribe, getProgressInfo);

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

export function Playground() {
  // Subscribe to the global analysis store
  const analysisState = useSyncExternalStore(subscribe, getAnalysisState);
  const { isLoading, response, error, queryState } = analysisState;

  const handleRunAnalysis = async (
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
    await runAnalysis(query, newQueryState, model);
  };

  const handleRetry = () => {
    dismissError();
  };

  const handleClearResults = () => {
    clearResults();
  };

  return (
    <div className="flex h-full flex-col">
      <Header
        title="Playground"
        description="Interactive CIO analysis environment"
      />

      <div className="flex-1 overflow-y-auto p-6">
        <div className="space-y-6">
          {/* Row 1: Query Builder + CIO Decision */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Query Builder */}
            <div>
              <QueryBuilder
                onRunAnalysis={handleRunAnalysis}
                isLoading={isLoading}
                initialQueryState={queryState}
              />
            </div>

            {/* CIO Decision */}
            <div>
              {error ? (
                <div className="rounded-lg border border-destructive bg-destructive/10 p-6 h-full">
                  <div className="flex items-start gap-3">
                    <AlertCircle className="h-5 w-5 text-destructive mt-0.5" />
                    <div className="flex-1">
                      <h3 className="font-semibold text-destructive mb-2">
                        Analysis Failed
                      </h3>
                      <p className="text-sm text-muted-foreground mb-4">
                        {error}
                      </p>
                      <Button variant="outline" size="sm" onClick={handleRetry}>
                        Dismiss
                      </Button>
                    </div>
                  </div>
                </div>
              ) : isLoading ? (
                <div className="space-y-4 rounded-lg border bg-card p-6 h-full">
                  <ProgressIndicator />
                  <div className="pt-2 space-y-3">
                    <Skeleton className="h-8 w-32" />
                    <Skeleton className="h-24 w-full" />
                    <Skeleton className="h-24 w-full" />
                    <Skeleton className="h-16 w-full" />
                  </div>
                </div>
              ) : response ? (
                <div className="space-y-4">
                  <DecisionPanel
                    decision={response.final_decision}
                    response={response}
                  />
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
                <div className="flex h-full items-center justify-center rounded-lg border border-dashed bg-card/50 min-h-[300px]">
                  <div className="text-center p-6">
                    <p className="text-muted-foreground">
                      Configure your query and click "Run Analysis" to see
                      results
                    </p>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Row 2: Agent Cards (ML, Fundamental, Sentiment) */}
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
            {/* ML Baseline */}
            <div>
              {isLoading ? (
                <div className="space-y-4 rounded-lg border bg-card p-6">
                  <Skeleton className="h-6 w-24" />
                  <Skeleton className="h-4 w-32" />
                  <div className="grid grid-cols-2 gap-3">
                    <Skeleton className="h-12 w-full" />
                    <Skeleton className="h-12 w-full" />
                    <Skeleton className="h-12 w-full" />
                    <Skeleton className="h-12 w-full" />
                  </div>
                  <Skeleton className="h-32 w-full" />
                </div>
              ) : response ? (
                <MLBaselineCard mlBaseline={response.ml_baseline} />
              ) : (
                <div className="flex h-full items-center justify-center rounded-lg border border-dashed bg-card/50 min-h-[250px]">
                  <div className="text-center p-6">
                    <p className="text-sm text-muted-foreground">
                      ML Baseline will appear here
                    </p>
                  </div>
                </div>
              )}
            </div>

            {/* Fundamental Analysis */}
            <div>
              {isLoading ? (
                <div className="space-y-4 rounded-lg border bg-card p-6">
                  <Skeleton className="h-6 w-36" />
                  <Skeleton className="h-4 w-28" />
                  <div className="flex gap-2">
                    <Skeleton className="h-6 w-16" />
                    <Skeleton className="h-6 w-16" />
                  </div>
                  <Skeleton className="h-20 w-full" />
                  <Skeleton className="h-4 w-24" />
                </div>
              ) : response ? (
                <FundamentalCard
                  fundamentalOutput={response.fundamental_output}
                  horizon={response.ml_baseline?.horizon}
                  threshold={response.ml_baseline?.threshold_value}
                />
              ) : (
                <div className="flex h-full items-center justify-center rounded-lg border border-dashed bg-card/50 min-h-[250px]">
                  <div className="text-center p-6">
                    <p className="text-sm text-muted-foreground">
                      Fundamental Analysis will appear here
                    </p>
                  </div>
                </div>
              )}
            </div>

            {/* Sentiment Analysis */}
            <div>
              {isLoading ? (
                <div className="space-y-4 rounded-lg border bg-card p-6">
                  <Skeleton className="h-6 w-36" />
                  <Skeleton className="h-4 w-32" />
                  <Skeleton className="h-20 w-full" />
                  <Skeleton className="h-4 w-24" />
                </div>
              ) : response ? (
                <SentimentCard
                  sentimentOutput={response.sentiment_output}
                  horizon={response.ml_baseline?.horizon}
                  threshold={response.ml_baseline?.threshold_value}
                />
              ) : (
                <div className="flex h-full items-center justify-center rounded-lg border border-dashed bg-card/50 min-h-[250px]">
                  <div className="text-center p-6">
                    <p className="text-sm text-muted-foreground">
                      Sentiment Analysis will appear here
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
