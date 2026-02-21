import { useState, useEffect } from "react";
import { Header } from "../../components/layout/Header";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "../../components/ui/card";
import { Label } from "../../components/ui/label";
import { Select } from "../../components/ui/select";
import { Slider } from "../../components/ui/slider";
import { Button } from "../../components/ui/button";
import { Badge } from "../../components/ui/badge";
import { DistributionChart } from "../../components/charts/DistributionChart";
import { EmptyChartState } from "../../components/charts/EmptyChartState";
import { ChartSkeleton } from "../../components/charts/ChartSkeleton";
import { ProbabilityFanChart } from "../../components/charts/ProbabilityFanChart";
import {
  getMLBaseline,
  getErrorMessage,
  getForecastOverlay,
  type ForecastOverlayData,
} from "../../services/api";
import type { TimeHorizon } from "../../types/dashboard";
import { AlertCircle, Info } from "lucide-react";
import {
  Popover,
  PopoverTrigger,
  PopoverContent,
} from "../../components/ui/popover";
import { Calendar } from "../../components/ui/calendar";
import { CalendarIcon } from "lucide-react";

const STORAGE_KEY = "mllab_last_result";

// Minimum date: January 1, 2023
const MIN_DATE = new Date(2023, 0, 1);

export function MLLab() {
  const [ticker, setTicker] = useState("NVDA");
  const [horizon, setHorizon] = useState<TimeHorizon>("14d");
  const [threshold, setThreshold] = useState(5);
  const [direction, setDirection] = useState<"above" | "below">("above");
  const [selectedDate, setSelectedDate] = useState<Date>(new Date());

  // API state
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mlData, setMLData] = useState<{
    mean: number;
    stdDev: number;
    probability: number;
    allHorizons: Array<{
      horizon: TimeHorizon;
      mean: number;
      stdDev: number;
      probPositive: number;
    }>;
  } | null>(null);

  // Forecast overlay state
  const [forecastData, setForecastData] = useState<ForecastOverlayData | null>(
    null
  );
  const [isForecastLoading, setIsForecastLoading] = useState(false);

  // Load last result from sessionStorage on mount
  useEffect(() => {
    try {
      const stored = sessionStorage.getItem(STORAGE_KEY);
      if (stored) {
        const parsed = JSON.parse(stored);
        if (parsed.mlData) setMLData(parsed.mlData);
        if (parsed.forecastData) setForecastData(parsed.forecastData);
        if (parsed.ticker) setTicker(parsed.ticker);
        if (parsed.horizon) setHorizon(parsed.horizon);
        if (parsed.threshold !== undefined) setThreshold(parsed.threshold);
        if (parsed.direction) setDirection(parsed.direction);
        if (parsed.selectedDate) setSelectedDate(new Date(parsed.selectedDate));
        console.log("✅ Restored previous ML Lab session");
      }
    } catch (err) {
      console.error("Failed to restore session data:", err);
      sessionStorage.removeItem(STORAGE_KEY);
    }
  }, []);

  // Save to sessionStorage whenever mlData or params change
  useEffect(() => {
    if (mlData) {
      try {
        sessionStorage.setItem(
          STORAGE_KEY,
          JSON.stringify({
            mlData,
            forecastData,
            ticker,
            horizon,
            threshold,
            direction,
            selectedDate: selectedDate.toISOString().split("T")[0],
          })
        );
      } catch (err) {
        console.error("Failed to save to session:", err);
      }
    }
  }, [
    mlData,
    forecastData,
    ticker,
    horizon,
    threshold,
    direction,
    selectedDate,
  ]);

  // Fetch ML data from API (manual trigger)
  const handleRunAnalysis = async () => {
    setIsLoading(true);
    setError(null);

    try {
      const dateStr = selectedDate.toISOString().split("T")[0];
      const response = await getMLBaseline(
        ticker,
        dateStr,
        undefined,
        threshold
      );

      // Find current horizon data
      const currentHorizonData = response.predictions.find(
        (p) => p.horizon === horizon
      );

      if (currentHorizonData) {
        setMLData({
          mean: currentHorizonData.mean_return,
          stdDev: currentHorizonData.std_dev,
          probability:
            direction === "above"
              ? currentHorizonData.prob_threshold ||
                currentHorizonData.prob_positive
              : 1 -
                (currentHorizonData.prob_threshold ||
                  currentHorizonData.prob_positive),
          allHorizons: response.predictions.map((p) => ({
            horizon: p.horizon,
            mean: p.mean_return,
            stdDev: p.std_dev,
            probPositive: p.prob_positive,
          })),
        });
      }

      // Fetch forecast overlay data
      setIsForecastLoading(true);
      try {
        const forecastResponse = await getForecastOverlay(ticker, dateStr);
        setForecastData(forecastResponse);
      } catch (forecastErr) {
        console.error("Failed to fetch forecast overlay:", forecastErr);
        // Don't set error state here, just log it
      } finally {
        setIsForecastLoading(false);
      }
    } catch (err) {
      const errorMessage = getErrorMessage(err);
      setError(errorMessage);
      console.error("Failed to fetch ML data:", err);
    } finally {
      setIsLoading(false);
    }
  };

  const handleClearResults = () => {
    setMLData(null);
    setForecastData(null);
    setError(null);
    sessionStorage.removeItem(STORAGE_KEY);
  };

  return (
    <div className="flex h-full flex-col">
      <Header title="ML Lab" description="LSTM baseline exploration" />

      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-6xl space-y-6">
          {/* Controls */}
          <Card>
            <CardHeader>
              <CardTitle>LSTM Baseline Controls</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                {/* Column 1: Ticker and Date stacked */}
                <div className="space-y-4">
                  <div className="space-y-2">
                    <Label htmlFor="ml-ticker">Ticker</Label>
                    <select
                      id="ml-ticker"
                      value={ticker}
                      onChange={(e) => setTicker(e.target.value)}
                      className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 font-mono"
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
                    </select>
                  </div>

                  <div className="space-y-2">
                    <Label>Date </Label>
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
                          disabled={(date) =>
                            date > new Date() || date < MIN_DATE
                          }
                        />
                      </PopoverContent>
                    </Popover>
                  </div>
                </div>

                {/* Column 2: Horizon */}
                <div className="space-y-2">
                  <Label htmlFor="ml-horizon">Horizon</Label>
                  <Select
                    id="ml-horizon"
                    value={horizon}
                    onChange={(e) => setHorizon(e.target.value as TimeHorizon)}
                  >
                    <option value="1d">1 day</option>
                    <option value="7d">7 days</option>
                    <option value="14d">14 days</option>
                    <option value="30d">30 days</option>
                  </Select>
                </div>

                {/* Column 3: Direction */}
                <div className="space-y-2">
                  <Label>Direction</Label>
                  <div className="flex gap-2">
                    <Button
                      variant={direction === "above" ? "default" : "outline"}
                      className="flex-1"
                      onClick={() => setDirection("above")}
                    >
                      Above
                    </Button>
                    <Button
                      variant={direction === "below" ? "default" : "outline"}
                      className="flex-1"
                      onClick={() => setDirection("below")}
                    >
                      Below
                    </Button>
                  </div>
                </div>
              </div>

              <div className="mt-4 space-y-2">
                <div className="flex items-center justify-between">
                  <Label htmlFor="ml-threshold">Threshold</Label>
                  <Badge variant="outline">{threshold.toFixed(1)}%</Badge>
                </div>
                <Slider
                  id="ml-threshold"
                  min={-20}
                  max={20}
                  step={0.5}
                  value={threshold}
                  onChange={(e) => setThreshold(Number(e.target.value))}
                />
              </div>

              <div className="mt-4 space-y-2">
                <Button
                  onClick={handleRunAnalysis}
                  disabled={isLoading || !ticker}
                  className="w-full"
                  size="lg"
                >
                  {isLoading ? "Running Analysis..." : "Run Analysis"}
                </Button>
                {mlData && !isLoading && (
                  <Button
                    onClick={handleClearResults}
                    variant="outline"
                    className="w-full"
                    size="sm"
                  >
                    Clear Results
                  </Button>
                )}
              </div>
            </CardContent>
          </Card>

          {/* Error Display */}
          {error && (
            <Card className="border-destructive">
              <CardContent className="pt-6">
                <div className="flex items-start gap-3">
                  <AlertCircle className="h-5 w-5 text-destructive mt-0.5" />
                  <div>
                    <h3 className="font-semibold text-destructive mb-1">
                      Failed to Load Data
                    </h3>
                    <p className="text-sm text-muted-foreground">{error}</p>
                  </div>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Distribution Visualization */}
          {isLoading ? (
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle>Return Distribution</CardTitle>
                </div>
              </CardHeader>
              <CardContent>
                <ChartSkeleton type="distribution" />
              </CardContent>
            </Card>
          ) : mlData ? (
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle>Return Distribution</CardTitle>
                  <Popover>
                    <PopoverTrigger asChild>
                      <button className="flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium text-muted-foreground hover:bg-accent hover:text-accent-foreground transition-colors">
                        <Info className="h-4 w-4" />
                        How to Read
                      </button>
                    </PopoverTrigger>
                    <PopoverContent align="end" className="w-80">
                      <div className="space-y-3">
                        <h4 className="font-semibold text-sm">
                          Understanding the Distribution Chart
                        </h4>

                        <div className="space-y-2 text-xs">
                          <div>
                            <p className="font-medium text-purple-600 dark:text-purple-400">
                              Purple Card (Top)
                            </p>
                            <p className="text-muted-foreground">
                              Shows the probability that the return will exceed
                              your threshold. Calculated using cumulative
                              distribution.
                            </p>
                          </div>

                          <div>
                            <p className="font-medium">Bell Curve</p>
                            <p className="text-muted-foreground">
                              Y-axis = Probability Density (not probability).
                              The area under the curve represents probability.
                            </p>
                          </div>

                          <div>
                            <p className="font-medium text-primary">
                              Blue Line (Mean)
                            </p>
                            <p className="text-muted-foreground">
                              Model's predicted expected return. 50% chance
                              actual return is above/below this.
                            </p>
                          </div>

                          <div>
                            <p className="font-medium">Dashed Lines (±1σ)</p>
                            <p className="text-muted-foreground">
                              One standard deviation bounds. ~68% of outcomes
                              fall within this range.
                            </p>
                          </div>

                          <div>
                            <p className="font-medium text-purple-600 dark:text-purple-400">
                              Purple Line
                            </p>
                            <p className="text-muted-foreground">
                              Your threshold for comparison with the prediction.
                            </p>
                          </div>

                          <div className="pt-2 border-t">
                            <p className="font-medium">Bottom Cards</p>
                            <p className="text-muted-foreground">
                              Show -1σ, mean, and +1σ values with their
                              cumulative probabilities P(X ≤ value).
                            </p>
                          </div>
                        </div>
                      </div>
                    </PopoverContent>
                  </Popover>
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                <DistributionChart
                  mean={mlData.mean}
                  stdDev={mlData.stdDev}
                  threshold={threshold}
                  thresholdLabel={`${
                    direction === "above" ? "Above" : "Below"
                  } ${threshold.toFixed(1)}%`}
                />
              </CardContent>
            </Card>
          ) : !mlData ? (
            <Card>
              <CardContent className="pt-6">
                <EmptyChartState
                  title="Ready to Analyze"
                  description="Configure your parameters and click 'Run Analysis' to see ML predictions"
                  icon="chart"
                />
              </CardContent>
            </Card>
          ) : null}

          {/* Probability Fan Chart */}
          {isLoading || isForecastLoading ? (
            <Card>
              <CardHeader>
                <CardTitle>Probability Fan Chart</CardTitle>
              </CardHeader>
              <CardContent>
                <ChartSkeleton type="area" />
              </CardContent>
            </Card>
          ) : forecastData ? (
            <Card>
              <CardContent className="pt-6">
                <ProbabilityFanChart
                  ticker={forecastData.ticker}
                  predictionDate={forecastData.prediction_date}
                  startPrice={forecastData.start_price}
                  horizons={forecastData.horizons}
                  priceData={forecastData.price_data}
                  threshold={threshold}
                  horizon={horizon}
                />
              </CardContent>
            </Card>
          ) : null}

          {/* Textual Interpretation */}
          {!isLoading && mlData && (
            <Card>
              <CardHeader>
                <CardTitle>Model Interpretation</CardTitle>
              </CardHeader>
              <CardContent>
                <p className="leading-relaxed text-muted-foreground">
                  ML predicts{" "}
                  <span className="font-semibold text-foreground">
                    {ticker}
                  </span>{" "}
                  {horizon} mean return of{" "}
                  <span
                    className={`font-semibold ${
                      mlData.mean >= 0 ? "text-success" : "text-destructive"
                    }`}
                  >
                    {mlData.mean >= 0 ? "+" : ""}
                    {mlData.mean.toFixed(2)}%
                  </span>{" "}
                  with σ={mlData.stdDev.toFixed(2)}%, giving a{" "}
                  <span className="font-semibold text-primary">
                    {(
                      mlData.allHorizons.find((h) => h.horizon === horizon)
                        ?.probPositive! * 100
                    ).toFixed(0)}
                    %
                  </span>{" "}
                  probability of positive return and{" "}
                  <span className="font-semibold text-primary">
                    {(mlData.probability * 100).toFixed(0)}%
                  </span>{" "}
                  probability of return{" "}
                  {direction === "above" ? "exceeding" : "below"}{" "}
                  {threshold > 0 ? "+" : ""}
                  {threshold.toFixed(1)}%.
                </p>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
