import { useState, useEffect } from "react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "../../components/ui/card";
import { Label } from "../../components/ui/label";
import { Select } from "../../components/ui/select";
import { Slider } from "../../components/ui/slider";
import { Textarea } from "../../components/ui/textarea";
import { Button } from "../../components/ui/button";
import {
  Popover,
  PopoverTrigger,
  PopoverContent,
} from "../../components/ui/popover";
import { Calendar } from "../../components/ui/calendar";
import { Play, CalendarIcon } from "lucide-react";
import type {
  TimeHorizon,
  QuestionType,
  QueryState,
} from "../../types/dashboard";

// Minimum date: January 1, 2023
const MIN_DATE = new Date(2023, 0, 1);

interface QueryBuilderProps {
  onRunAnalysis: (
    ticker: string,
    horizon: TimeHorizon,
    query: string,
    threshold?: number,
    model?: string,
    analysisDate?: string
  ) => void;
  isLoading?: boolean;
  initialQueryState?: QueryState | null;
}

export function QueryBuilder({
  onRunAnalysis,
  isLoading,
  initialQueryState,
}: QueryBuilderProps) {
  const [ticker, setTicker] = useState("NVDA");
  const [selectedDate, setSelectedDate] = useState(new Date());
  const [horizon, setHorizon] = useState<TimeHorizon>("14d");
  const [questionType, setQuestionType] =
    useState<QuestionType>("up_threshold");
  const [threshold, setThreshold] = useState(5);
  const [model, setModel] = useState("gemini-2.5-flash-lite-preview-09-2025");
  const [initialized, setInitialized] = useState(false);

  // Restore state from initialQueryState on mount
  useEffect(() => {
    if (initialQueryState && !initialized) {
      if (initialQueryState.ticker) setTicker(initialQueryState.ticker);
      if (initialQueryState.horizon) setHorizon(initialQueryState.horizon);
      if (initialQueryState.threshold !== undefined)
        setThreshold(initialQueryState.threshold);
      if (initialQueryState.model) setModel(initialQueryState.model);
      if (initialQueryState.analysisDate) {
        const date = new Date(initialQueryState.analysisDate);
        if (!isNaN(date.getTime())) {
          setSelectedDate(date);
        }
      }
      setInitialized(true);
    }
  }, [initialQueryState, initialized]);

  // Format date in YYYY-MM-DD using local timezone (not UTC)
  const formatLocalDate = (date: Date): string => {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
  };

  // Generate query preview
  const generateQuery = () => {
    const horizonText = {
      "1d": "1 day",
      "7d": "7 days",
      "14d": "14 days",
      "30d": "30 days",
    }[horizon];

    let questionText = "";
    if (questionType === "up_any") {
      questionText = "going up at all";
    } else if (questionType === "up_threshold") {
      questionText = `going up at least ${threshold}%`;
    } else {
      questionText = `dropping at least ${threshold}%`;
    }

    const dateString = formatLocalDate(selectedDate);
    return `Today is ${dateString}. Analyze the probability of ${ticker} ${questionText} in the next ${horizonText}.`;
  };

  const handleRunAnalysis = () => {
    onRunAnalysis(
      ticker,
      horizon,
      generateQuery(),
      threshold,
      model,
      formatLocalDate(selectedDate)
    );
  };

  return (
    <Card className="h-full">
      <CardHeader>
        <CardTitle className="text-lg">Query Builder</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Ticker Selection */}
        <div className="space-y-2">
          <Label htmlFor="ticker">Ticker Symbol</Label>
          <Select
            id="ticker"
            value={ticker}
            onChange={(e) => setTicker(e.target.value)}
            className="font-mono"
          >
            <optgroup label="🌟 Magnificent 7">
              <option value="NVDA">NVDA - NVIDIA</option>
              <option value="TSLA">TSLA - Tesla</option>
              <option value="AAPL">AAPL - Apple</option>
              <option value="META">META - Meta (Facebook)</option>
              <option value="NFLX">NFLX - Netflix</option>
              <option value="AMZN">AMZN - Amazon</option>
              <option value="GOOGL">GOOGL - Alphabet (Google)</option>
            </optgroup>
            <optgroup label="📈 Growth & Speculative">
              <option value="ORCL">ORCL - Oracle</option>
              <option value="PLTR">PLTR - Palantir</option>
              <option value="APP">APP - AppLovin</option>
              <option value="RDDT">RDDT - Reddit</option>
              <option value="TSM">TSM - Taiwan Semiconductor</option>
              <option value="ACHR">ACHR - Archer Aviation</option>
              <option value="OKLO">OKLO - Oklo</option>
              <option value="HOOD">HOOD - Robinhood</option>
              <option value="COIN">COIN - Coinbase</option>
              <option value="MSTR">MSTR - MicroStrategy</option>
              <option value="AMD">AMD - AMD</option>
              <option value="SOFI">SOFI - SoFi</option>
              <option value="GME">GME - GameStop</option>
              <option value="CVNA">CVNA - Carvana</option>
              <option value="BB">BB - BlackBerry</option>
              <option value="IBM">IBM - IBM</option>
              <option value="GE">GE - General Electric</option>
              <option value="BA">BA - Boeing</option>
            </optgroup>
          </Select>
        </div>

        {/* Analysis Date */}
        <div className="space-y-2">
          <Label htmlFor="analysisDate" className="mr-2">
            Analysis Date
          </Label>
          <Popover>
            <PopoverTrigger asChild>
              <Button
                variant="outline"
                className="w-full justify-start text-left font-normal"
              >
                <CalendarIcon className="mr-2 h-4 w-4" />
                {selectedDate.toLocaleDateString("en-US", {
                  month: "long",
                  day: "numeric",
                  year: "numeric",
                })}
              </Button>
            </PopoverTrigger>
            <PopoverContent className="w-auto p-0" align="start">
              <Calendar
                selected={selectedDate}
                onSelect={(date) => {
                  if (date) {
                    setSelectedDate(date);
                  }
                }}
                disabled={(date) => date > new Date() || date < MIN_DATE}
              />
            </PopoverContent>
          </Popover>
        </div>

        {/* Time Horizon */}
        <div className="space-y-2">
          <Label htmlFor="horizon">Time Horizon</Label>
          <Select
            id="horizon"
            value={horizon}
            onChange={(e) => setHorizon(e.target.value as TimeHorizon)}
          >
            <option value="1d">1 day</option>
            <option value="7d">7 days</option>
            <option value="14d">14 days</option>
            <option value="30d">30 days</option>
          </Select>
        </div>

        {/* Question Type */}
        <div className="space-y-2">
          <Label>Question Type</Label>
          <div className="space-y-2">
            <label className="flex items-center space-x-2">
              <input
                type="radio"
                name="questionType"
                value="up_any"
                checked={questionType === "up_any"}
                onChange={() => setQuestionType("up_any")}
                className="accent-primary"
              />
              <span className="text-sm">Probability of going up at all</span>
            </label>
            <label className="flex items-center space-x-2">
              <input
                type="radio"
                name="questionType"
                value="up_threshold"
                checked={questionType === "up_threshold"}
                onChange={() => setQuestionType("up_threshold")}
                className="accent-primary"
              />
              <span className="text-sm">
                Probability of going up at least X%
              </span>
            </label>
            <label className="flex items-center space-x-2">
              <input
                type="radio"
                name="questionType"
                value="down_threshold"
                checked={questionType === "down_threshold"}
                onChange={() => setQuestionType("down_threshold")}
                className="accent-primary"
              />
              <span className="text-sm">
                Probability of dropping at least X%
              </span>
            </label>
          </div>
        </div>

        {/* Threshold Slider */}
        {questionType !== "up_any" && (
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <Label htmlFor="threshold">Threshold</Label>
              <span className="text-sm font-medium">{threshold}%</span>
            </div>
            <Slider
              id="threshold"
              min={0}
              max={20}
              step={0.5}
              value={threshold}
              onChange={(e) => setThreshold(Number(e.target.value))}
            />
          </div>
        )}

        {/* Generated Query Preview */}
        <div className="space-y-2">
          <Label htmlFor="queryPreview">Generated Query</Label>
          <Textarea
            id="queryPreview"
            value={generateQuery()}
            readOnly
            className="resize-none font-mono text-xs"
            rows={4}
          />
        </div>

        {/* Model Selection */}
        <div className="space-y-2">
          <Label htmlFor="model">Model</Label>
          <Select
            id="model"
            value={model}
            onChange={(e) => setModel(e.target.value)}
          >
            <option value="gemini-2.5-flash-lite-preview-09-2025">
              Gemini 2.5 Flash Lite (Default)
            </option>
            <option value="gemini-2.5-flash">Gemini 2.5 Flash</option>
            <option value="gemini-2.5-pro">Gemini 2.5 Pro</option>
          </Select>
        </div>

        {/* Run Analysis Button */}
        <Button
          onClick={handleRunAnalysis}
          disabled={isLoading}
          className="w-full"
          size="lg"
        >
          {isLoading ? (
            <>Analyzing...</>
          ) : (
            <>
              <Play className="h-4 w-4" />
              Run Analysis
            </>
          )}
        </Button>
      </CardContent>
    </Card>
  );
}
