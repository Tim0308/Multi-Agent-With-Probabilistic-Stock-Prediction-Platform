import {
  ComposedChart,
  Line,
  Area,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Legend,
  ReferenceLine,
} from "recharts";
import type { HorizonForecast } from "../../services/api";
import type { TimeHorizon } from "../../types/dashboard";
import { AnimatedNumber } from "../ui/animated-number";
import { Info } from "lucide-react";
import { Popover, PopoverTrigger, PopoverContent } from "../ui/popover";

interface ProbabilityFanChartProps {
  ticker: string;
  predictionDate: string;
  startPrice: number | null;
  horizons: HorizonForecast[];
  priceData: Array<{ date: string; price: number }>;
  threshold?: number;
  horizon?: TimeHorizon;
}

/**
 * Probability Fan Chart Component - Simplified with graduated bands
 */
export function ProbabilityFanChart({
  ticker,
  predictionDate,
  startPrice,
  horizons,
  priceData,
  threshold = 5,
  horizon,
}: ProbabilityFanChartProps) {
  // Safety checks
  if (
    !horizons ||
    horizons.length === 0 ||
    !priceData ||
    priceData.length === 0 ||
    !startPrice
  ) {
    return (
      <div className="flex h-64 items-center justify-center text-muted-foreground">
        <p>No forecast data available</p>
      </div>
    );
  }

  // Filter horizons to only the selected one if horizon is provided
  const filteredHorizons = horizon
    ? horizons.filter((h) => h.horizon === horizon)
    : horizons;

  // Transform data - Use Start and End points ONLY to guarantee straight lines
  // This avoids "bending" caused by missing data points (weekends) on a categorical axis

  // 1. Identify key dates
  const targetHorizon = filteredHorizons[filteredHorizons.length - 1]; // Use the longest/selected horizon
  const endDate = targetHorizon.end_date;

  // 2. Create a set of all relevant dates (price data + start + end)
  const dateSet = new Set<string>();
  // Add price data dates (only those within range)
  priceData.forEach((p) => {
    if (new Date(p.date) <= new Date(endDate)) {
      dateSet.add(p.date);
    }
  });
  dateSet.add(predictionDate);
  dateSet.add(endDate);

  // 3. Sort dates
  const sortedDates = Array.from(dateSet).sort(
    (a, b) => new Date(a).getTime() - new Date(b).getTime()
  );

  // 4. Map to chart data
  const chartData = sortedDates.map((date) => {
    const pricePoint = priceData.find((p) => p.date === date);
    const actualPrice = pricePoint ? pricePoint.price : null;

    // Forecast values are ONLY defined at Start and End dates
    let forecastValues: any = {
      meanPrice: null,
      p50Upper: null,
      p50Lower: null,
      p68Upper: null,
      p68Lower: null,
      p95Upper: null,
      p95Lower: null,
      thresholdPrice: null,
    };

    if (date === predictionDate) {
      // START POINT: All values = Start Price
      forecastValues = {
        meanPrice: startPrice,
        p50Upper: startPrice,
        p50Lower: startPrice,
        p68Upper: startPrice,
        p68Lower: startPrice,
        p95Upper: startPrice,
        p95Lower: startPrice,
        thresholdPrice: startPrice,
      };
    } else if (date === endDate) {
      // END POINT: Full predicted values
      const h = targetHorizon;

      const meanReturn = h.mean_prediction;
      const stdDev = h.std_dev; // Full std dev at horizon

      // Calculate bands
      const p50Upper = meanReturn + 0.674 * stdDev;
      const p50Lower = meanReturn - 0.674 * stdDev;
      const p68Upper = meanReturn + 1 * stdDev;
      const p68Lower = meanReturn - 1 * stdDev;
      const p95Upper = meanReturn + 2 * stdDev;
      const p95Lower = meanReturn - 2 * stdDev;

      forecastValues = {
        meanPrice: startPrice * (1 + meanReturn / 100),
        p50Upper: startPrice * (1 + p50Upper / 100),
        p50Lower: startPrice * (1 + p50Lower / 100),
        p68Upper: startPrice * (1 + p68Upper / 100),
        p68Lower: startPrice * (1 + p68Lower / 100),
        p95Upper: startPrice * (1 + p95Upper / 100),
        p95Lower: startPrice * (1 + p95Lower / 100),
        thresholdPrice: startPrice * (1 + threshold / 100),
      };
    }

    return {
      date,
      actualPrice,
      ...forecastValues,
    };
  });

  // Calculate summary statistics
  const finalData =
    chartData.find((d) => d.date === endDate) ||
    chartData[chartData.length - 1];
  const allWithinBand = filteredHorizons.filter((h) => h.within_band).length;
  const totalWithActual = filteredHorizons.filter(
    (h) => h.actual_return !== null
  ).length;

  return (
    <div className="space-y-4 animate-in fade-in slide-in-from-bottom-4 duration-700">
      {/* Chart Title */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <h4 className="text-sm font-semibold">
            {ticker} - Probability Fan Chart
          </h4>
          <Popover>
            <PopoverTrigger asChild>
              <button className="flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-muted-foreground hover:bg-accent hover:text-accent-foreground transition-colors">
                <Info className="h-3.5 w-3.5" />
                How to Read
              </button>
            </PopoverTrigger>
            <PopoverContent align="start" className="w-80">
              <div className="space-y-3">
                <h4 className="font-semibold text-sm">
                  Understanding the Probability Fan Chart
                </h4>

                <div className="space-y-2 text-xs">
                  <div>
                    <p className="font-medium text-primary">
                      Mean Forecast (Blue Line)
                    </p>
                    <p className="text-muted-foreground">
                      Model's expected price trajectory based on predicted
                      returns.
                    </p>
                  </div>

                  <div>
                    <p className="font-medium text-purple-600 dark:text-purple-400">
                      Target Line (Purple)
                    </p>
                    <p className="text-muted-foreground">
                      Your threshold for comparison (+{threshold}% from start
                      price).
                    </p>
                  </div>

                  <div>
                    <p className="font-medium text-green-600 dark:text-green-500">
                      Best Case (Green Dashed)
                    </p>
                    <p className="text-muted-foreground">
                      Optimistic scenario at +2σ (95% confidence upper bound).
                    </p>
                  </div>

                  <div>
                    <p className="font-medium text-red-500 dark:text-red-400">
                      Worst Case (Red Dashed)
                    </p>
                    <p className="text-muted-foreground">
                      Pessimistic scenario at -2σ (95% confidence lower bound).
                    </p>
                  </div>

                  <div>
                    <p className="font-medium">Actual Price (Black Line)</p>
                    <p className="text-muted-foreground">
                      Real price movement for comparison with predictions.
                    </p>
                  </div>

                  <div>
                    <p className="font-medium text-blue-600 dark:text-blue-400">
                      Shaded Bands
                    </p>
                    <p className="text-muted-foreground">
                      Probability ranges showing uncertainty (±1σ, ±2σ
                      confidence intervals).
                    </p>
                  </div>
                </div>
              </div>
            </PopoverContent>
          </Popover>
        </div>
        {totalWithActual > 0 && (
          <div className="text-xs text-muted-foreground">
            Accuracy: {allWithinBand}/{totalWithActual} within prediction range
          </div>
        )}
      </div>

      {/* Main Chart */}
      <div className="h-96 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={chartData}>
            <CartesianGrid
              strokeDasharray="3 3"
              className="stroke-muted"
              opacity={0.3}
            />

            <XAxis
              dataKey="date"
              className="text-xs text-muted-foreground"
              tick={{ fontSize: 11 }}
              tickFormatter={(value) => {
                const date = new Date(value);
                return `${date.getMonth() + 1}/${date.getDate()}`;
              }}
            />

            <YAxis
              className="text-xs text-muted-foreground"
              tick={{ fontSize: 11 }}
              tickFormatter={(value) => `$${value.toFixed(2)}`}
              domain={["auto", "auto"]}
              padding={{ top: 20, bottom: 20 }}
            />

            <Tooltip
              contentStyle={{
                backgroundColor: "hsl(var(--card))",
                border: "1px solid hsl(var(--border))",
                borderRadius: "8px",
                boxShadow: "0 4px 6px -1px rgb(0 0 0 / 0.1)",
                fontSize: "12px",
              }}
              labelFormatter={(value) => `Date: ${value}`}
              formatter={(value: number, name: string) => {
                // Handle null values in tooltip
                if (value === null || value === undefined) return [];

                const labels: Record<string, string> = {
                  actualPrice: "Actual Price",
                  meanPrice: "Mean Forecast",
                  thresholdPrice: `Target (+${threshold}%)`,
                  // 68% CI (±1σ)
                  p68Upper: "Above Average (+1σ)",
                  p68Lower: "Below Average (-1σ)",
                  // 50% CI
                  p50Upper: "Most Likely Upper",
                  p50Lower: "Most Likely Lower",
                };

                // Skip p95Upper and p95Lower from Area components (they're shown via Line components)
                // The Line components have custom names "Best Case (+2σ)" and "Worst Case (-2σ)"
                if (name === "p95Upper" || name === "p95Lower") return [];

                return [`$${value.toFixed(2)}`, labels[name] || name];
              }}
            />

            <Legend wrapperStyle={{ fontSize: "12px" }} iconType="line" />

            {/* Reference line at start price */}
            <ReferenceLine
              y={startPrice}
              stroke="hsl(var(--muted-foreground))"
              strokeDasharray="3 3"
              strokeWidth={1}
              label={{ value: "Start", position: "right", fontSize: 10 }}
            />

            {/* Prediction start marker */}
            <ReferenceLine
              x={predictionDate}
              stroke="hsl(280, 60%, 55%)"
              strokeDasharray="5 5"
              strokeWidth={2}
              label={{
                value: "Forecast Start",
                position: "top",
                fontSize: 11,
                fill: "hsl(280, 60%, 55%)",
                fontWeight: 600,
              }}
            />

            {/* Graduated probability bands using baseValue approach */}
            {/* ±2σ upper */}
            <Area
              type="linear"
              dataKey="p95Upper"
              baseValue={startPrice}
              fill="hsl(205, 87%, 45%)"
              fillOpacity={0.12}
              stroke="none"
              isAnimationActive={false}
              legendType="none"
              connectNulls={true}
            />
            {/* ±2σ lower */}
            <Area
              type="linear"
              dataKey="p95Lower"
              baseValue={startPrice}
              fill="hsl(205, 87%, 45%)"
              fillOpacity={0.12}
              stroke="none"
              isAnimationActive={false}
              legendType="none"
              connectNulls={true}
            />

            {/* ±1σ upper */}
            <Area
              type="linear"
              dataKey="p68Upper"
              baseValue={startPrice}
              fill="hsl(205, 87%, 45%)"
              fillOpacity={0.18}
              stroke="none"
              isAnimationActive={false}
              legendType="none"
              connectNulls={true}
            />
            {/* ±1σ lower */}
            <Area
              type="linear"
              dataKey="p68Lower"
              baseValue={startPrice}
              fill="hsl(205, 87%, 45%)"
              fillOpacity={0.18}
              stroke="none"
              isAnimationActive={false}
              legendType="none"
              connectNulls={true}
            />

            {/* 50% CI upper */}
            <Area
              type="linear"
              dataKey="p50Upper"
              baseValue={startPrice}
              fill="hsl(205, 87%, 45%)"
              fillOpacity={0.25}
              stroke="none"
              isAnimationActive={false}
              legendType="none"
              connectNulls={true}
            />
            {/* 50% CI lower */}
            <Area
              type="linear"
              dataKey="p50Lower"
              baseValue={startPrice}
              fill="hsl(205, 87%, 45%)"
              fillOpacity={0.25}
              stroke="none"
              isAnimationActive={false}
              legendType="none"
              connectNulls={true}
            />

            {/* Target line (purple) */}
            <Line
              type="linear"
              dataKey="thresholdPrice"
              stroke="hsl(280, 70%, 50%)"
              strokeWidth={2.5}
              dot={false}
              name={`Target (+${threshold}%)`}
              connectNulls={true}
            />

            {/* Best case line (green) - +2σ */}
            <Line
              type="linear"
              dataKey="p95Upper"
              stroke="hsl(142, 76%, 36%)"
              strokeWidth={2}
              strokeDasharray="4 2"
              dot={false}
              name="Best Case (+2σ)"
              connectNulls={true}
            />

            {/* Worst case line (red) - -2σ */}
            <Line
              type="linear"
              dataKey="p95Lower"
              stroke="hsl(0, 84%, 60%)"
              strokeWidth={2}
              strokeDasharray="4 2"
              dot={false}
              name="Worst Case (-2σ)"
              connectNulls={true}
            />

            {/* Mean line (deep ocean blue) */}
            <Line
              type="linear"
              dataKey="meanPrice"
              stroke="hsl(205, 87%, 45%)"
              strokeWidth={3.5}
              dot={false}
              name="Mean Forecast"
              connectNulls={true}
            />

            {/* Actual price line */}
            <Line
              type="linear"
              dataKey="actualPrice"
              stroke="hsl(0, 0%, 20%)"
              strokeWidth={3}
              dot={false}
              activeDot={{ r: 5, fill: "hsl(0, 0%, 20%)" }}
              name="Actual Price"
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4 animate-in fade-in slide-in-from-bottom-2 duration-700 delay-200">
        <div className="rounded-lg border border-green-500/30 bg-gradient-to-br from-green-500/10 to-green-500/5 p-3 text-center shadow-sm">
          <div className="text-xs font-medium text-muted-foreground mb-1">
            Best Case (+2σ)
          </div>
          <div className="text-lg font-bold text-green-600 dark:text-green-500">
            <AnimatedNumber
              value={finalData?.p95Upper || startPrice}
              decimals={2}
              prefix="$"
              duration={1000}
            />
          </div>
        </div>

        <div className="rounded-lg border border-primary/30 bg-gradient-to-br from-primary/10 to-primary/5 p-3 text-center shadow-sm">
          <div className="text-xs font-medium text-muted-foreground mb-1">
            Mean Forecast
          </div>
          <div className="text-lg font-bold text-primary">
            <AnimatedNumber
              value={finalData?.meanPrice || startPrice}
              decimals={2}
              prefix="$"
              duration={1000}
            />
          </div>
        </div>

        <div className="rounded-lg border border-red-500/30 bg-gradient-to-br from-red-500/10 to-red-500/5 p-3 text-center shadow-sm">
          <div className="text-xs font-medium text-muted-foreground mb-1">
            Worst Case (-2σ)
          </div>
          <div className="text-lg font-bold text-red-600 dark:text-red-500">
            <AnimatedNumber
              value={finalData?.p95Lower || startPrice}
              decimals={2}
              prefix="$"
              duration={1000}
            />
          </div>
        </div>

        <div className="rounded-lg border border-purple-500/30 bg-gradient-to-br from-purple-500/10 to-purple-500/5 p-3 text-center shadow-sm">
          <div className="text-xs font-medium text-muted-foreground mb-1">
            Target (+{threshold}%)
          </div>
          <div className="text-lg font-bold text-purple-600 dark:text-purple-400">
            <AnimatedNumber
              value={finalData?.thresholdPrice || startPrice}
              decimals={2}
              prefix="$"
              duration={1000}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
