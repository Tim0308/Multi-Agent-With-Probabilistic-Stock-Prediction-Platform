import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "../../components/ui/card";
import { Badge } from "../../components/ui/badge";
import { ProbabilityGauge } from "../../components/charts/ProbabilityGauge";
import type {
  FinalDecision,
  AnalysisResponse,
  ProbabilityEvent,
  TimeHorizon,
} from "../../types/dashboard";
import {
  TrendingUp,
  TrendingDown,
  Minus,
  ChevronDown,
  ChevronUp,
  Brain,
  FlaskConical,
  MessageSquare,
  Info,
} from "lucide-react";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "../../components/ui/popover";
import { useState } from "react";

// Helper: Extract horizon from event string (e.g., "up 7 days" -> 7)
function extractHorizonFromEvent(event: string): number | null {
  const match = event.match(/(\d+)\s*(?:day|days|d)/i);
  return match ? parseInt(match[1], 10) : null;
}

// Helper: Convert TimeHorizon to days
function horizonToDays(horizon: TimeHorizon): number {
  const map: Record<TimeHorizon, number> = {
    "1d": 1,
    "7d": 7,
    "14d": 14,
    "30d": 30,
  };
  return map[horizon] || 7;
}

// Helper: Format event string nicely
// e.g., "up_3%_in_30d" -> "Up 3% in 30 days"
// e.g., "up_in_30d" -> "Up in 30 days"
// e.g., "up 7 days" -> "Up 7 days"
function formatEventName(event: string): string {
  if (!event) return "";

  // Handle underscore format: "up_3%_in_30d" or "up_in_30d"
  if (event.includes("_")) {
    return event
      .replace(/_/g, " ")
      .replace(/(\d+)d\b/g, "$1 days") // "30d" -> "30 days"
      .replace(/\b(\w)/g, (c) => c.toUpperCase()) // Capitalize first letter of each word
      .trim();
  }

  // Handle space format: "up 7 days"
  return event.replace(/\b(\w)/g, (c) => c.toUpperCase()).trim();
}

// Helper: Check if event contains a threshold percentage
function eventHasThreshold(event: string): boolean {
  // Match patterns like "3%", "3.0%", etc.
  return /\d+\.?\d*%/.test(event);
}

// Helper: Extract threshold from event (e.g., "up_3%_in_30d" -> 3)
function extractThresholdFromEvent(event: string): number | null {
  const match = event.match(/(\d+\.?\d*)%/);
  return match ? parseFloat(match[1]) : null;
}

// Helper: Find best matching probability for horizon AND threshold
function findBestProbabilityForHorizon(
  probabilities: ProbabilityEvent[],
  targetHorizon: TimeHorizon,
  targetThreshold?: number // e.g., 0.03 for 3%
): ProbabilityEvent | null {
  if (!probabilities || probabilities.length === 0) return null;

  const targetDays = horizonToDays(targetHorizon);
  const targetThresholdPercent = targetThreshold ? targetThreshold * 100 : null; // Convert 0.03 to 3

  // Sort by best match: threshold match > horizon match > distance
  const sorted = [...probabilities].sort((a, b) => {
    const aDays = extractHorizonFromEvent(a.event);
    const bDays = extractHorizonFromEvent(b.event);
    const aThreshold = extractThresholdFromEvent(a.event);
    const bThreshold = extractThresholdFromEvent(b.event);
    const aHasThreshold = eventHasThreshold(a.event);
    const bHasThreshold = eventHasThreshold(b.event);

    // Priority 1: Events with threshold (user asked for specific %) over generic "up"
    if (targetThresholdPercent !== null) {
      // Exact threshold match is best
      const aThresholdMatch =
        aThreshold !== null &&
        Math.abs(aThreshold - targetThresholdPercent) < 0.1;
      const bThresholdMatch =
        bThreshold !== null &&
        Math.abs(bThreshold - targetThresholdPercent) < 0.1;

      if (aThresholdMatch && !bThresholdMatch) return -1;
      if (bThresholdMatch && !aThresholdMatch) return 1;

      // If neither matches exactly, prefer ones with ANY threshold over generic "up"
      if (aHasThreshold && !bHasThreshold) return -1;
      if (bHasThreshold && !aHasThreshold) return 1;
    }

    // Priority 2: Horizon match
    const aHorizonMatch = aDays === targetDays;
    const bHorizonMatch = bDays === targetDays;

    if (aHorizonMatch && !bHorizonMatch) return -1;
    if (bHorizonMatch && !aHorizonMatch) return 1;

    // Priority 3: Distance from target horizon
    const aDist = aDays ? Math.abs(aDays - targetDays) : 999;
    const bDist = bDays ? Math.abs(bDays - targetDays) : 999;
    return aDist - bDist;
  });

  return sorted[0];
}

// Probability Bar Component for visual comparison
interface ProbabilityBarProps {
  label: string;
  probability: number;
  color: string;
  icon: React.ReactNode;
  sublabel?: string;
  weight?: number; // Optional weight to show contribution
}

function ProbabilityBar({
  label,
  probability,
  color,
  icon,
  sublabel,
  weight,
}: ProbabilityBarProps) {
  const percentage = probability * 100;

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          {icon}
          <span className="text-sm font-medium">{label}</span>
          {weight !== undefined && (
            <span className="text-xs text-muted-foreground">
              ({(weight * 100).toFixed(0)}% weight)
            </span>
          )}
        </div>
        <span className="text-sm font-bold">{percentage.toFixed(0)}%</span>
      </div>
      <div className="relative h-3 w-full rounded-full bg-muted overflow-hidden">
        <div
          className={`absolute left-0 top-0 h-full rounded-full transition-all duration-500 ${color}`}
          style={{ width: `${percentage}%` }}
        />
        {/* Center line at 50% */}
        <div className="absolute left-1/2 top-0 h-full w-0.5 bg-border -translate-x-0.5" />
      </div>
      {sublabel && <p className="text-xs text-muted-foreground">{sublabel}</p>}
    </div>
  );
}

interface DecisionPanelProps {
  decision: FinalDecision;
  response?: AnalysisResponse;
}

export function DecisionPanel({ decision, response }: DecisionPanelProps) {
  // Safely extract ml_baseline data from root level (not orchestrator_output)
  const mlBaseline = response?.ml_baseline;
  const targetHorizon = mlBaseline?.horizon || "7d";

  // Use prob_threshold (probability of exceeding user's threshold) if available,
  // otherwise fall back to prob_positive (probability of any positive return)
  const mlBaselineProbability =
    mlBaseline?.prob_threshold ??
    mlBaseline?.prob_positive ??
    decision.weighted_probability ??
    0.5;

  // State for expanding full rationale
  const [showFullRationale, setShowFullRationale] = useState(false);

  // Helper: Get sentiment label from probability
  const getSentimentLabel = (prob: number): string => {
    if (prob >= 0.65) return "Very Positive";
    if (prob >= 0.55) return "Positive";
    if (prob >= 0.45) return "Neutral";
    if (prob >= 0.35) return "Negative";
    return "Very Negative";
  };

  // Helper: Get fundamental label from probability
  const getFundamentalLabel = (prob: number): string => {
    if (prob >= 0.65) return "Strong Buy";
    if (prob >= 0.55) return "Bullish";
    if (prob >= 0.45) return "Neutral";
    if (prob >= 0.35) return "Bearish";
    return "Strong Sell";
  };

  // Extract probabilities matching the user's horizon
  const fundamentalProbabilities = Array.isArray(
    response?.fundamental_output?.output
  )
    ? response.fundamental_output.output
    : [];
  const sentimentProbabilities = Array.isArray(
    response?.sentiment_output?.output
  )
    ? response.sentiment_output.output
    : [];

  // Get the threshold value the user asked about (e.g., 0.03 for 3%)
  const targetThreshold = mlBaseline?.threshold_value;

  const bestFundamental = findBestProbabilityForHorizon(
    fundamentalProbabilities,
    targetHorizon,
    targetThreshold
  );
  const bestSentiment = findBestProbabilityForHorizon(
    sentimentProbabilities,
    targetHorizon,
    targetThreshold
  );

  const fundamentalProb = bestFundamental?.probability ?? 0.5;
  const sentimentProb = bestSentiment?.probability ?? 0.5;

  // Helper: Clean markdown formatting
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
      .replace(/\*\*/g, "") // Remove bold
      .replace(/\*/g, "") // Remove italic/emphasis
      .replace(/__/g, "") // Remove underline
      .replace(/_/g, "") // Remove underscores
      .replace(/##/g, "") // Remove headings
      .replace(/\[([^\]]+)\]\([^\)]+\)/g, "$1"); // Links to plain text
  };

  const DecisionIcon =
    decision.decision === "BUY"
      ? TrendingUp
      : decision.decision === "SELL"
      ? TrendingDown
      : Minus;

  const decisionColor =
    decision.decision === "BUY"
      ? "text-success border-success"
      : decision.decision === "SELL"
      ? "text-destructive border-destructive"
      : "text-muted-foreground border-muted-foreground";

  return (
    <Card className="h-full">
      <CardHeader>
        <CardTitle className="text-lg">CIO Decision</CardTitle>
      </CardHeader>
      <CardContent className="space-y-6">
        {/* Decision Badge */}
        <div className="flex items-center justify-center">
          <div className={`flex flex-col items-center space-y-4`}>
            <div
              className={`flex items-center gap-3 rounded-lg border-2 ${decisionColor} px-8 py-4 shadow-lg`}
            >
              <DecisionIcon className="h-8 w-8" />
              <span className="text-4xl font-bold">{decision.decision}</span>
            </div>
            <Badge variant="outline" className="text-sm">
              Confidence: {(decision.confidence * 100).toFixed(0)}%
            </Badge>
          </div>
        </div>

        {/* Probability Gauge */}
        <div className="flex justify-center">
          <div className="relative">
            <ProbabilityGauge
              value={decision.weighted_probability}
              label="Weighted Probability"
              size={190}
            />
          </div>
        </div>

        {/* Rationale */}
        <div className="space-y-2">
          <h4 className="text-sm font-semibold">Rationale</h4>
          <p
            className={`text-sm text-muted-foreground leading-relaxed whitespace-pre-line ${
              showFullRationale ? "" : "line-clamp-3"
            }`}
          >
            {showFullRationale
              ? cleanMarkdown(decision.rationale)
              : cleanMarkdown(decision.rationale.split("\n\n")[0])}
          </p>
          <button
            onClick={() => setShowFullRationale(!showFullRationale)}
            className="flex items-center gap-1 text-primary text-xs hover:underline"
          >
            {showFullRationale ? (
              <>
                Show less <ChevronUp className="h-3 w-3" />
              </>
            ) : (
              <>
                View full explanation <ChevronDown className="h-3 w-3" />
              </>
            )}
          </button>
        </div>

        {/* Agent Probability Comparison Chart */}
        {response && mlBaseline && (
          <div className="space-y-4">
            <div className="flex items-center gap-1.5">
              <h4 className="text-sm font-semibold">Contributing Factors</h4>
              <Popover>
                <PopoverTrigger asChild>
                  <button className="text-muted-foreground hover:text-foreground transition-colors">
                    <Info className="h-3.5 w-3.5" />
                  </button>
                </PopoverTrigger>
                <PopoverContent align="center" className="w-[320px]">
                  <div className="space-y-2 text-xs leading-relaxed">
                    <p>
                      <strong>ML Baseline:</strong> Statistical probability from
                      LSTM model based on historical price patterns.
                    </p>
                    <p>
                      <strong>Fundamentals:</strong> LLM-assessed probability
                      based on earnings, news, and economic data.
                    </p>
                    <p>
                      <strong>Sentiment:</strong> LLM-assessed probability based
                      on social media sentiment (Twitter, Reddit).
                    </p>
                    <p className="text-muted-foreground pt-1 border-t">
                      The CIO dynamically weighs these factors based on data
                      quality, time horizon, and agreement between sources.
                    </p>
                  </div>
                </PopoverContent>
              </Popover>
            </div>

            {/* Probability Bar Chart */}
            <div className="space-y-4 p-4 rounded-lg border bg-muted/30">
              <ProbabilityBar
                label="ML Baseline"
                probability={mlBaselineProbability}
                color="bg-blue-500"
                icon={<Brain className="h-4 w-4 text-blue-500" />}
                sublabel={
                  mlBaseline?.threshold_value !== undefined
                    ? `P(return > ${(mlBaseline.threshold_value * 100).toFixed(
                        1
                      )}%) over ${mlBaseline.horizon}`
                    : mlBaseline?.mean_return !== undefined
                    ? `μ=${(mlBaseline.mean_return * 100).toFixed(1)}% over ${
                        mlBaseline.horizon
                      }`
                    : undefined
                }
              />

              <ProbabilityBar
                label="Fundamentals"
                probability={fundamentalProb}
                color="bg-blue-500"
                icon={<FlaskConical className="h-4 w-4 text-blue-500" />}
                sublabel={
                  bestFundamental
                    ? `${getFundamentalLabel(
                        fundamentalProb
                      )} · ${formatEventName(bestFundamental.event)}`
                    : getFundamentalLabel(fundamentalProb)
                }
              />

              <ProbabilityBar
                label="Sentiment"
                probability={sentimentProb}
                color="bg-blue-500"
                icon={<MessageSquare className="h-4 w-4 text-blue-500" />}
                sublabel={
                  bestSentiment
                    ? `${getSentimentLabel(sentimentProb)} · ${formatEventName(
                        bestSentiment.event
                      )}`
                    : getSentimentLabel(sentimentProb)
                }
              />
            </div>

            {/* Legend */}
            <div className="flex items-center justify-center gap-4 text-xs text-muted-foreground">
              <span>0% (Bearish)</span>
              <div className="flex-1 h-px bg-border" />
              <span>50%</span>
              <div className="flex-1 h-px bg-border" />
              <span>100% (Bullish)</span>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
