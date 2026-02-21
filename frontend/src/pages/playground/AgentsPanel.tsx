import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "../../components/ui/card";
import { Badge } from "../../components/ui/badge";
import { DistributionChart } from "../../components/charts/DistributionChart";
import type {
  AnalysisResponse,
  MLProbabilityResult,
  FundamentalOutput,
  SentimentOutput,
} from "../../types/dashboard";
import { useState } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";

// Helper: Clean markdown formatting from analysis text
const cleanMarkdown = (text: string): string => {
  if (!text) return "";
  return text
    .replace(/\$([^$]+)\$/g, (_, expr) => {
      // Handle LaTeX expressions like $\mu=+1.64\%$
      return expr
        .replace(/\\mu/g, "μ")
        .replace(/\\sigma/g, "σ")
        .replace(/\\ge/g, "≥")
        .replace(/\\le/g, "≤")
        .replace(/\\approx/g, "≈")
        .replace(/\\%/g, "%")
        .replace(/\\/g, "");
    })
    .replace(/\\ge\b/g, "≥")
    .replace(/\\le\b/g, "≤")
    .replace(/\\approx\b/g, "≈")
    .replace(/\*\*/g, "") // Remove bold markers
    .replace(/\*/g, "") // Remove italic markers
    .replace(/__/g, "") // Remove underline markers
    .replace(/_/g, " ") // Replace underscores with spaces for readability
    .replace(/##/g, "") // Remove heading markers
    .replace(/\[([^\]]+)\]\([^\)]+\)/g, "$1"); // Convert links to plain text
};

// Helper: Truncate text to approximately N words
const truncateToWords = (text: string, wordCount: number): string => {
  if (!text) return "";
  const words = text.split(/\s+/);
  if (words.length <= wordCount) return text;
  return words.slice(0, wordCount).join(" ") + "...";
};

// Helper: Format event name to be more readable
const formatEventName = (event: string): string => {
  return event
    .replace(/_/g, " ")
    .replace(/(\d+)d\b/g, "$1 days")
    .replace(/(\d+)%/g, "$1%")
    .replace(/\bup\b/gi, "↑ Up")
    .replace(/\bdown\b/gi, "↓ Down")
    .replace(/\bin\b/gi, "in");
};

// Helper: Extract horizon from event name (e.g., "up_in_30d" -> "30d")
const extractHorizonFromEvent = (event: string): string | null => {
  const match = event.match(/(\d+d)/);
  return match ? match[1] : null;
};

// Helper: Check if event contains a threshold percentage
const eventHasThreshold = (event: string): boolean => {
  return /\d+\.?\d*%/.test(event);
};

// Helper: Extract threshold percentage from event (e.g., "up_3%_in_30d" -> 3)
const extractThresholdFromEvent = (event: string): number | null => {
  const match = event.match(/(\d+\.?\d*)%/);
  return match ? parseFloat(match[1]) : null;
};

// Helper: Sort probabilities to prioritize those matching the requested horizon AND threshold
const sortByHorizonAndThresholdMatch = (
  probs: { event: string; probability: number }[],
  requestedHorizon?: string,
  requestedThreshold?: number // e.g., 0.03 for 3%
): { event: string; probability: number }[] => {
  if (!probs.length) return probs;

  const targetThresholdPercent = requestedThreshold
    ? requestedThreshold * 100
    : null;

  return [...probs].sort((a, b) => {
    const aHorizon = extractHorizonFromEvent(a.event);
    const bHorizon = extractHorizonFromEvent(b.event);
    const aThreshold = extractThresholdFromEvent(a.event);
    const bThreshold = extractThresholdFromEvent(b.event);
    const aHasThreshold = eventHasThreshold(a.event);
    const bHasThreshold = eventHasThreshold(b.event);

    // Priority 1: Exact threshold match (if user asked for specific %)
    if (targetThresholdPercent !== null) {
      const aThresholdMatch =
        aThreshold !== null &&
        Math.abs(aThreshold - targetThresholdPercent) < 0.1;
      const bThresholdMatch =
        bThreshold !== null &&
        Math.abs(bThreshold - targetThresholdPercent) < 0.1;

      if (aThresholdMatch && !bThresholdMatch) return -1;
      if (bThresholdMatch && !aThresholdMatch) return 1;

      // Prefer events with ANY threshold over generic "up/down"
      if (aHasThreshold && !bHasThreshold) return -1;
      if (bHasThreshold && !aHasThreshold) return 1;
    }

    // Priority 2: Horizon match
    if (requestedHorizon) {
      const aHorizonMatch = aHorizon === requestedHorizon ? 1 : 0;
      const bHorizonMatch = bHorizon === requestedHorizon ? 1 : 0;

      if (aHorizonMatch !== bHorizonMatch) {
        return bHorizonMatch - aHorizonMatch;
      }
    }

    return 0;
  });
};

// ============ ML Baseline Card ============
interface MLBaselineCardProps {
  mlBaseline?: MLProbabilityResult;
}

export function MLBaselineCard({ mlBaseline }: MLBaselineCardProps) {
  // Use prob_threshold if user asked for a specific threshold, otherwise prob_positive
  const hasThreshold =
    mlBaseline?.threshold_value !== undefined &&
    mlBaseline.threshold_value !== 0;
  const mlProb = hasThreshold
    ? mlBaseline?.prob_threshold ?? mlBaseline?.prob_positive ?? 0.5
    : mlBaseline?.prob_positive ?? 0.5;
  const mlMean = mlBaseline?.mean_return ?? 0;
  const mlStdDev = mlBaseline?.std_dev ?? 0;

  return (
    <Card className="h-full">
      <CardHeader>
        <CardTitle className="text-base">ML Baseline</CardTitle>
        <CardDescription>LSTM Prediction</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid grid-cols-2 gap-3 text-sm">
          <div>
            <span className="text-muted-foreground">Horizon</span>
            <p className="font-medium">{mlBaseline?.horizon || "N/A"}</p>
          </div>
          <div>
            <span className="text-muted-foreground">Mean Return</span>
            <p
              className={`font-medium ${
                mlMean >= 0 ? "text-success" : "text-destructive"
              }`}
            >
              {mlMean >= 0 ? "+" : ""}
              {(mlMean * 100).toFixed(2)}%
            </p>
          </div>
          <div>
            <span className="text-muted-foreground">Std Dev</span>
            <p className="font-medium">
              {((mlBaseline?.std_dev ?? 0) * 100).toFixed(2)}%
            </p>
          </div>
          <div>
            <span className="text-muted-foreground">
              {hasThreshold
                ? `P(>${(mlBaseline!.threshold_value! * 100).toFixed(1)}%)`
                : "P(Positive)"}
            </span>
            <p className="font-medium">{(mlProb * 100).toFixed(0)}%</p>
          </div>
        </div>

        <div>
          <h5 className="mb-2 text-xs font-semibold text-muted-foreground">
            Distribution
          </h5>
          <DistributionChart
            mean={mlMean * 100}
            stdDev={mlStdDev * 100}
            threshold={(mlBaseline?.threshold_value ?? 0) * 100}
            thresholdLabel={`Threshold: ${(
              (mlBaseline?.threshold_value ?? 0) * 100
            ).toFixed(1)}%`}
          />
        </div>
      </CardContent>
    </Card>
  );
}

// ============ Fundamental Analysis Card ============
interface FundamentalCardProps {
  fundamentalOutput?: FundamentalOutput;
  horizon?: string;
  threshold?: number; // e.g., 0.03 for 3%
}

export function FundamentalCard({
  fundamentalOutput,
  horizon,
  threshold,
}: FundamentalCardProps) {
  const [showFull, setShowFull] = useState(false);

  // Sort probabilities to prioritize those matching the requested horizon AND threshold
  const sortedProbs = Array.isArray(fundamentalOutput?.output)
    ? sortByHorizonAndThresholdMatch(
        fundamentalOutput.output,
        horizon,
        threshold
      )
    : [];

  // Get the primary probability (first one after sorting - should match horizon + threshold)
  const primaryProb = sortedProbs[0] || null;

  // Get secondary probabilities
  const secondaryProbs = sortedProbs.slice(1);

  return (
    <Card className="h-full">
      <CardHeader className="pb-3">
        <CardTitle className="text-base">Fundamental Analysis</CardTitle>
        <CardDescription>
          {!Array.isArray(fundamentalOutput?.output) &&
          fundamentalOutput?.output?.recommendation
            ? fundamentalOutput.output.recommendation
            : "Financial Data Analysis"}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Primary Probability - Highlighted */}
        {primaryProb && (
          <div className="rounded-lg border-2 border-blue-500/30 bg-blue-500/5 p-3">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-foreground">
                {formatEventName(primaryProb.event)}
              </span>
              <span className="text-lg font-bold text-blue-600 dark:text-blue-400">
                {(primaryProb.probability * 100).toFixed(0)}%
              </span>
            </div>
          </div>
        )}

        {/* Data Sources */}
        <div className="flex flex-wrap gap-1.5">
          {fundamentalOutput?.sources_used &&
            Object.entries(fundamentalOutput.sources_used).map(
              ([source, count]) => (
                <Badge key={source} variant="outline" className="text-xs">
                  {source}: {count}
                </Badge>
              )
            )}
        </div>

        {/* Analysis Text - Show ~100 words */}
        <div className="text-sm space-y-2">
          <p className="text-muted-foreground leading-relaxed whitespace-pre-line">
            {showFull
              ? cleanMarkdown(
                  fundamentalOutput?.analysis || "No analysis available"
                )
              : truncateToWords(
                  cleanMarkdown(
                    fundamentalOutput?.analysis || "No analysis available"
                  ),
                  80
                )}
          </p>
          {fundamentalOutput?.analysis &&
            fundamentalOutput.analysis.split(/\s+/).length > 80 && (
              <button
                onClick={() => setShowFull(!showFull)}
                className="flex items-center gap-1 text-primary text-xs hover:underline"
              >
                {showFull ? (
                  <>
                    Show less <ChevronUp className="h-3 w-3" />
                  </>
                ) : (
                  <>
                    Read full analysis <ChevronDown className="h-3 w-3" />
                  </>
                )}
              </button>
            )}
        </div>

        {/* Secondary Probabilities - Compact */}
        {secondaryProbs.length > 0 && (
          <div className="pt-2 border-t">
            <p className="text-xs text-muted-foreground mb-2">
              Other predictions:
            </p>
            <div className="space-y-1">
              {secondaryProbs.map((prob, idx) => (
                <div
                  key={idx}
                  className="flex items-center justify-between text-xs"
                >
                  <span className="text-muted-foreground">
                    {formatEventName(prob.event)}
                  </span>
                  <span className="font-medium">
                    {(prob.probability * 100).toFixed(0)}%
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

// ============ Sentiment Analysis Card ============
interface SentimentCardProps {
  sentimentOutput?: SentimentOutput;
  horizon?: string;
  threshold?: number; // e.g., 0.03 for 3%
}

export function SentimentCard({
  sentimentOutput,
  horizon,
  threshold,
}: SentimentCardProps) {
  const [showFull, setShowFull] = useState(false);

  // Sort probabilities to prioritize those matching the requested horizon AND threshold
  const sortedProbs = Array.isArray(sentimentOutput?.output)
    ? sortByHorizonAndThresholdMatch(sentimentOutput.output, horizon, threshold)
    : [];

  // Get the primary probability (first one after sorting - should match horizon + threshold)
  const primaryProb = sortedProbs[0] || null;

  // Get secondary probabilities
  const secondaryProbs = sortedProbs.slice(1);

  return (
    <Card className="h-full">
      <CardHeader className="pb-3">
        <CardTitle className="text-base">Sentiment Analysis</CardTitle>
        <CardDescription>
          {!Array.isArray(sentimentOutput?.output) &&
          sentimentOutput?.output?.sentiment_summary
            ? sentimentOutput.output.sentiment_summary
            : "Social Media Sentiment"}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Primary Probability - Highlighted */}
        {primaryProb && (
          <div className="rounded-lg border-2 border-green-500/30 bg-green-500/5 p-3">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-foreground">
                {formatEventName(primaryProb.event)}
              </span>
              <span className="text-lg font-bold text-green-600 dark:text-green-400">
                {(primaryProb.probability * 100).toFixed(0)}%
              </span>
            </div>
          </div>
        )}

        {/* Data Sources - Twitter/Reddit breakdown */}
        {sentimentOutput?.sources_breakdown && (
          <div className="flex flex-wrap gap-1.5">
            {sentimentOutput.sources_breakdown.twitter !== undefined && (
              <Badge variant="outline" className="text-xs">
                𝕏 Twitter: {sentimentOutput.sources_breakdown.twitter}
              </Badge>
            )}
            {sentimentOutput.sources_breakdown.reddit !== undefined && (
              <Badge variant="outline" className="text-xs">
                Reddit: {sentimentOutput.sources_breakdown.reddit}
              </Badge>
            )}
          </div>
        )}

        {/* Analysis Text - Show ~100 words */}
        <div className="text-sm space-y-2">
          <p className="text-muted-foreground leading-relaxed whitespace-pre-line">
            {showFull
              ? cleanMarkdown(
                  sentimentOutput?.analysis || "No analysis available"
                )
              : truncateToWords(
                  cleanMarkdown(
                    sentimentOutput?.analysis || "No analysis available"
                  ),
                  80
                )}
          </p>
          {sentimentOutput?.analysis &&
            sentimentOutput.analysis.split(/\s+/).length > 80 && (
              <button
                onClick={() => setShowFull(!showFull)}
                className="flex items-center gap-1 text-primary text-xs hover:underline"
              >
                {showFull ? (
                  <>
                    Show less <ChevronUp className="h-3 w-3" />
                  </>
                ) : (
                  <>
                    Read full analysis <ChevronDown className="h-3 w-3" />
                  </>
                )}
              </button>
            )}
        </div>

        {/* Secondary Probabilities - Compact */}
        {secondaryProbs.length > 0 && (
          <div className="pt-2 border-t">
            <p className="text-xs text-muted-foreground mb-2">
              Other predictions:
            </p>
            <div className="space-y-1">
              {secondaryProbs.map((prob, idx) => (
                <div
                  key={idx}
                  className="flex items-center justify-between text-xs"
                >
                  <span className="text-muted-foreground">
                    {formatEventName(prob.event)}
                  </span>
                  <span className="font-medium">
                    {(prob.probability * 100).toFixed(0)}%
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

// ============ Legacy AgentsPanel (for backward compatibility) ============
interface AgentsPanelProps {
  response: AnalysisResponse;
}

export function AgentsPanel({ response }: AgentsPanelProps) {
  return (
    <div className="space-y-4">
      <MLBaselineCard mlBaseline={response?.ml_baseline} />
      <FundamentalCard fundamentalOutput={response?.fundamental_output} />
      <SentimentCard sentimentOutput={response?.sentiment_output} />
    </div>
  );
}
