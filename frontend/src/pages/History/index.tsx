import { useState, useEffect } from "react";
import { Header } from "../../components/layout/Header";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "../../components/ui/card";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Select } from "../../components/ui/select";
import { Skeleton } from "../../components/ui/skeleton";
import {
  getAnalysisHistory,
  getHistoryStats,
  deleteAnalysis,
  getErrorMessage,
} from "../../services/api";
import type {
  AnalysisResponse,
  Decision,
  TimeHorizon,
} from "../../types/dashboard";
import {
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Legend,
  PieChart,
  Pie,
  Cell,
} from "recharts";
import {
  AlertCircle,
  ChevronDown,
  ChevronUp,
  Download,
  Trash2,
  Eye,
  TrendingUp,
  TrendingDown,
  Minus,
  Filter as FilterIcon,
} from "lucide-react";

export function History() {
  const [history, setHistory] = useState<AnalysisResponse[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedRuns, setSelectedRuns] = useState<Set<string>>(new Set());
  const [expandedRow, setExpandedRow] = useState<string | null>(null);
  const [detailViewRun, setDetailViewRun] = useState<AnalysisResponse | null>(
    null
  );

  // Filter states
  const [filterTicker, setFilterTicker] = useState("");
  const [filterDecision, setFilterDecision] = useState<Decision | "">("");
  const [filterHorizon, setFilterHorizon] = useState<TimeHorizon | "">("");
  const [showFilters, setShowFilters] = useState(false);

  // Stats
  const [stats, setStats] = useState<any>(null);

  // Load history on mount
  useEffect(() => {
    loadHistory();
    loadStats();
  }, []);

  const loadHistory = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const response = await getAnalysisHistory({ limit: 100 });
      console.log("History loaded:", response.runs.length, "runs");
      setHistory(response.runs);
    } catch (err) {
      const errorMessage = getErrorMessage(err);
      setError(errorMessage);
      console.error("Failed to load history:", err);
    } finally {
      setIsLoading(false);
    }
  };

  const loadStats = async () => {
    try {
      const statsData = await getHistoryStats();
      setStats(statsData);
    } catch (err) {
      console.error("Failed to load stats:", err);
    }
  };

  const handleDelete = async (runId: string) => {
    if (!confirm("Are you sure you want to delete this analysis run?")) return;

    try {
      await deleteAnalysis(runId);
      setHistory((prev) => prev.filter((r) => r.run_id !== runId));
      setSelectedRuns((prev) => {
        const next = new Set(prev);
        next.delete(runId);
        return next;
      });
      await loadStats(); // Refresh stats
    } catch (err) {
      console.error("Failed to delete run:", err);
      alert("Failed to delete run");
    }
  };

  const toggleRun = (id: string | undefined) => {
    if (!id) return;
    const newSelected = new Set(selectedRuns);
    if (newSelected.has(id)) {
      newSelected.delete(id);
    } else {
      newSelected.add(id);
    }
    setSelectedRuns(newSelected);
  };

  const toggleExpanded = (id: string | undefined) => {
    if (!id) return;
    setExpandedRow(expandedRow === id ? null : id);
  };

  // Filter history
  const filteredHistory = history.filter((run) => {
    if (
      filterTicker &&
      !run.orchestrator_output?.ticker
        ?.toUpperCase()
        .includes(filterTicker.toUpperCase())
    ) {
      return false;
    }
    if (filterDecision && run.final_decision?.decision !== filterDecision) {
      return false;
    }
    if (
      filterHorizon &&
      run.orchestrator_output?.time_period !== filterHorizon
    ) {
      return false;
    }
    return true;
  });

  // Prepare comparison data
  const comparisonData = filteredHistory
    .filter((run) => run.run_id && selectedRuns.has(run.run_id))
    .map((run) => ({
      id: run.run_id || "",
      timestamp: run.timestamp
        ? new Date(run.timestamp).toLocaleDateString()
        : "",
      ticker: run.orchestrator_output?.ticker || "N/A",
      probability: (run.final_decision?.weighted_probability || 0) * 100,
    }));

  // Decision colors
  const getDecisionColor = (decision: string) => {
    switch (decision) {
      case "BUY":
        return "text-success";
      case "SELL":
        return "text-destructive";
      default:
        return "text-muted-foreground";
    }
  };

  const getDecisionIcon = (decision: string) => {
    switch (decision) {
      case "BUY":
        return TrendingUp;
      case "SELL":
        return TrendingDown;
      default:
        return Minus;
    }
  };

  // Export to CSV
  const exportToCSV = () => {
    const csvRows = [
      [
        "Timestamp",
        "Ticker",
        "Horizon",
        "Decision",
        "Probability",
        "Confidence",
        "Run ID",
      ].join(","),
    ];

    filteredHistory.forEach((run) => {
      const row = [
        run.timestamp || "",
        run.orchestrator_output?.ticker || "",
        run.orchestrator_output?.time_period || "",
        run.final_decision?.decision || "",
        run.final_decision?.weighted_probability || 0,
        run.final_decision?.confidence || 0,
        run.run_id || "",
      ].join(",");
      csvRows.push(row);
    });

    const csv = csvRows.join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `analysis_history_${
      new Date().toISOString().split("T")[0]
    }.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // Pie chart colors
  const DECISION_COLORS = {
    BUY: "#22c55e",
    SELL: "#ef4444",
    HOLD: "#94a3b8",
  };

  // Strip markdown formatting symbols from text
  const stripMarkdown = (text: string | undefined): string => {
    if (!text) return "";
    return text
      .replace(/\*\*([^*]+)\*\*/g, "$1") // **bold** -> bold
      .replace(/\*([^*]+)\*/g, "$1") // *italic* -> italic
      .replace(/__([^_]+)__/g, "$1") // __bold__ -> bold
      .replace(/_([^_]+)_/g, "$1") // _italic_ -> italic
      .replace(/`([^`]+)`/g, "$1") // `code` -> code
      .replace(/#{1,6}\s*/g, "") // # headers
      .replace(/\n{3,}/g, "\n\n"); // Multiple newlines
  };

  return (
    <div className="flex h-full flex-col">
      <Header
        title="History & Scenarios"
        description="Explore and compare analysis runs over time"
      />

      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-7xl space-y-6">
          {/* Summary Statistics Dashboard */}
          {stats && (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
              <Card>
                <CardContent className="pt-6">
                  <div className="text-center">
                    <div className="text-3xl font-bold text-primary">
                      {stats.total_runs}
                    </div>
                    <div className="text-sm text-muted-foreground mt-1">
                      Total Analyses
                    </div>
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="pt-6">
                  <div className="text-center">
                    <div className="text-3xl font-bold text-success">
                      {stats.by_decision?.BUY || 0}
                    </div>
                    <div className="text-sm text-muted-foreground mt-1">
                      BUY Signals
                    </div>
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="pt-6">
                  <div className="text-center">
                    <div className="text-3xl font-bold text-destructive">
                      {stats.by_decision?.SELL || 0}
                    </div>
                    <div className="text-sm text-muted-foreground mt-1">
                      SELL Signals
                    </div>
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="pt-6">
                  <div className="text-center">
                    <div className="text-3xl font-bold text-muted-foreground">
                      {stats.by_decision?.HOLD || 0}
                    </div>
                    <div className="text-sm text-muted-foreground mt-1">
                      HOLD Signals
                    </div>
                  </div>
                </CardContent>
              </Card>
            </div>
          )}

          {/* Decision Distribution & Top Tickers */}
          {stats && stats.total_runs > 0 && (
            <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
              {/* Decision Distribution Pie Chart */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">
                    Decision Distribution
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={[
                            { name: "BUY", value: stats.by_decision?.BUY || 0 },
                            {
                              name: "SELL",
                              value: stats.by_decision?.SELL || 0,
                            },
                            {
                              name: "HOLD",
                              value: stats.by_decision?.HOLD || 0,
                            },
                          ].filter((d) => d.value > 0)}
                          cx="50%"
                          cy="50%"
                          labelLine={false}
                          label={({ name, percent }) =>
                            `${name}: ${((percent || 0) * 100).toFixed(0)}%`
                          }
                          outerRadius={80}
                          fill="#8884d8"
                          dataKey="value"
                        >
                          {[
                            { name: "BUY", value: stats.by_decision?.BUY || 0 },
                            {
                              name: "SELL",
                              value: stats.by_decision?.SELL || 0,
                            },
                            {
                              name: "HOLD",
                              value: stats.by_decision?.HOLD || 0,
                            },
                          ]
                            .filter((d) => d.value > 0)
                            .map((entry, index) => (
                              <Cell
                                key={`cell-${index}`}
                                fill={
                                  DECISION_COLORS[
                                    entry.name as keyof typeof DECISION_COLORS
                                  ]
                                }
                              />
                            ))}
                        </Pie>
                        <Tooltip />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                </CardContent>
              </Card>

              {/* Top Analyzed Tickers */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">
                    Most Analyzed Tickers
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="space-y-3">
                    {stats.top_tickers?.map((item: any, idx: number) => (
                      <div
                        key={item.ticker}
                        className="flex items-center justify-between"
                      >
                        <div className="flex items-center gap-3">
                          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-primary text-xs text-primary-foreground font-medium">
                            {idx + 1}
                          </span>
                          <span className="font-mono font-medium">
                            {item.ticker}
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <Badge variant="outline">{item.count} runs</Badge>
                          <div className="w-24 h-2 bg-muted rounded-full overflow-hidden">
                            <div
                              className="h-full bg-primary"
                              style={{
                                width: `${
                                  (item.count / stats.total_runs) * 100
                                }%`,
                              }}
                            />
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            </div>
          )}

          {/* Error State */}
          {error && (
            <Card className="border-destructive">
              <CardContent className="pt-6">
                <div className="flex items-center gap-3 text-destructive">
                  <AlertCircle className="h-5 w-5" />
                  <div>
                    <p className="font-semibold">Failed to load history</p>
                    <p className="text-sm">{error}</p>
                  </div>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Filters */}
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle className="text-base">Filters & Actions</CardTitle>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setShowFilters(!showFilters)}
                >
                  <FilterIcon className="h-4 w-4 mr-2" />
                  {showFilters ? "Hide" : "Show"} Filters
                </Button>
              </div>
            </CardHeader>
            {showFilters && (
              <CardContent>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
                  <div className="space-y-2">
                    <label className="text-sm font-medium">Ticker</label>
                    <Input
                      placeholder="e.g., NVDA"
                      value={filterTicker}
                      onChange={(e) => setFilterTicker(e.target.value)}
                      className="font-mono"
                    />
                  </div>

                  <div className="space-y-2">
                    <label className="text-sm font-medium">Decision</label>
                    <Select
                      value={filterDecision}
                      onChange={(e) =>
                        setFilterDecision(e.target.value as Decision | "")
                      }
                    >
                      <option value="">All Decisions</option>
                      <option value="BUY">BUY</option>
                      <option value="SELL">SELL</option>
                      <option value="HOLD">HOLD</option>
                    </Select>
                  </div>

                  <div className="space-y-2">
                    <label className="text-sm font-medium">Horizon</label>
                    <Select
                      value={filterHorizon}
                      onChange={(e) =>
                        setFilterHorizon(e.target.value as TimeHorizon | "")
                      }
                    >
                      <option value="">All Horizons</option>
                      <option value="1d">1 day</option>
                      <option value="7d">7 days</option>
                      <option value="14d">14 days</option>
                      <option value="30d">30 days</option>
                    </Select>
                  </div>

                  <div className="space-y-2">
                    <label className="text-sm font-medium">Actions</label>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={exportToCSV}
                      className="w-full"
                      disabled={filteredHistory.length === 0}
                    >
                      <Download className="h-4 w-4 mr-2" />
                      Export CSV
                    </Button>
                  </div>
                </div>
              </CardContent>
            )}
          </Card>

          {/* Loading State */}
          {isLoading && (
            <Card>
              <CardHeader>
                <CardTitle>Loading History...</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <Skeleton className="h-12 w-full" />
                <Skeleton className="h-12 w-full" />
                <Skeleton className="h-12 w-full" />
              </CardContent>
            </Card>
          )}

          {/* Recent Runs Table */}
          {!isLoading && !error && (
            <>
              <Card>
                <CardHeader>
                  <div className="flex items-center justify-between">
                    <CardTitle>
                      Analysis Runs ({filteredHistory.length}
                      {filteredHistory.length !== history.length &&
                        ` of ${history.length}`}
                      )
                    </CardTitle>
                    {selectedRuns.size > 0 && (
                      <Badge variant="outline">
                        {selectedRuns.size} selected
                      </Badge>
                    )}
                  </div>
                </CardHeader>
                <CardContent>
                  {filteredHistory.length === 0 ? (
                    <div className="py-12 text-center">
                      <p className="text-muted-foreground">
                        {history.length === 0
                          ? "No analysis runs yet. Run some analyses in the Playground!"
                          : "No runs match the current filters."}
                      </p>
                    </div>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full">
                        <thead>
                          <tr className="border-b text-left">
                            <th className="p-2 w-8"></th>
                            <th className="p-2 w-8"></th>
                            <th className="p-2 text-sm font-medium">
                              Timestamp
                            </th>
                            <th className="p-2 text-sm font-medium">Ticker</th>
                            <th className="p-2 text-sm font-medium">Horizon</th>
                            <th className="p-2 text-sm font-medium">
                              Decision
                            </th>
                            <th className="p-2 text-sm font-medium">
                              Probability
                            </th>
                            <th className="p-2 text-sm font-medium">
                              Confidence
                            </th>
                            <th className="p-2 text-sm font-medium">Actions</th>
                          </tr>
                        </thead>
                        <tbody>
                          {filteredHistory.map((run) => (
                            <>
                              <tr
                                key={run.run_id}
                                className="border-b transition-colors hover:bg-muted/50"
                              >
                                <td className="p-2">
                                  <button
                                    onClick={() => toggleExpanded(run.run_id)}
                                    className="p-1 hover:bg-accent rounded"
                                  >
                                    {expandedRow === run.run_id ? (
                                      <ChevronUp className="h-4 w-4" />
                                    ) : (
                                      <ChevronDown className="h-4 w-4" />
                                    )}
                                  </button>
                                </td>
                                <td className="p-2">
                                  <input
                                    type="checkbox"
                                    checked={
                                      run.run_id
                                        ? selectedRuns.has(run.run_id)
                                        : false
                                    }
                                    onChange={() => toggleRun(run.run_id)}
                                    className="accent-primary"
                                  />
                                </td>
                                <td className="p-2 text-sm text-muted-foreground">
                                  {run.timestamp
                                    ? new Date(run.timestamp).toLocaleString()
                                    : "N/A"}
                                </td>
                                <td className="p-2">
                                  <span className="font-mono text-sm font-medium">
                                    {run.orchestrator_output?.ticker || "N/A"}
                                  </span>
                                </td>
                                <td className="p-2">
                                  <Badge variant="outline">
                                    {run.orchestrator_output?.time_period ||
                                      "N/A"}
                                  </Badge>
                                </td>
                                <td className="p-2">
                                  <Badge
                                    variant={
                                      run.final_decision?.decision === "BUY"
                                        ? "success"
                                        : run.final_decision?.decision ===
                                          "SELL"
                                        ? "destructive"
                                        : "secondary"
                                    }
                                  >
                                    {run.final_decision?.decision || "N/A"}
                                  </Badge>
                                </td>
                                <td className="p-2 text-sm font-medium">
                                  {(
                                    (run.final_decision?.weighted_probability ||
                                      0) * 100
                                  ).toFixed(1)}
                                  %
                                </td>
                                <td className="p-2 text-sm text-muted-foreground">
                                  {(
                                    (run.final_decision?.confidence || 0) * 100
                                  ).toFixed(0)}
                                  %
                                </td>
                                <td className="p-2">
                                  <div className="flex items-center gap-2">
                                    <Button
                                      variant="ghost"
                                      size="sm"
                                      onClick={() => setDetailViewRun(run)}
                                    >
                                      <Eye className="h-4 w-4" />
                                    </Button>
                                    <Button
                                      variant="ghost"
                                      size="sm"
                                      onClick={() => handleDelete(run.run_id!)}
                                    >
                                      <Trash2 className="h-4 w-4 text-destructive" />
                                    </Button>
                                  </div>
                                </td>
                              </tr>

                              {/* Expanded Row Details */}
                              {expandedRow === run.run_id && (
                                <tr className="bg-muted/50">
                                  <td colSpan={9} className="p-4">
                                    <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                                      {/* Query & Metadata */}
                                      <div className="space-y-2">
                                        <h5 className="text-sm font-semibold">
                                          Query Details
                                        </h5>
                                        <div className="space-y-1 text-sm">
                                          <div>
                                            <span className="text-muted-foreground">
                                              Query:
                                            </span>
                                            <p className="font-mono text-xs mt-1 p-2 bg-card rounded">
                                              {run.user_query ||
                                                run.orchestrator_output
                                                  ?.refined_query ||
                                                "N/A"}
                                            </p>
                                          </div>
                                        </div>
                                      </div>

                                      {/* ML Baseline */}
                                      <div className="space-y-2">
                                        <h5 className="text-sm font-semibold">
                                          ML Baseline
                                        </h5>
                                        <div className="space-y-1 text-sm">
                                          <div className="flex justify-between">
                                            <span className="text-muted-foreground">
                                              Mean Return:
                                            </span>
                                            <span className="font-medium">
                                              {(
                                                (run.ml_baseline?.mean_return ||
                                                  0) * 100
                                              ).toFixed(2)}
                                              %
                                            </span>
                                          </div>
                                          <div className="flex justify-between">
                                            <span className="text-muted-foreground">
                                              Std Dev:
                                            </span>
                                            <span className="font-medium">
                                              {(
                                                (run.ml_baseline?.std_dev ||
                                                  0) * 100
                                              ).toFixed(2)}
                                              %
                                            </span>
                                          </div>
                                          <div className="flex justify-between">
                                            <span className="text-muted-foreground">
                                              P(Positive):
                                            </span>
                                            <span className="font-medium">
                                              {(
                                                (run.ml_baseline
                                                  ?.prob_positive || 0) * 100
                                              ).toFixed(0)}
                                              %
                                            </span>
                                          </div>
                                        </div>
                                      </div>

                                      {/* Performance Metrics */}
                                      <div className="space-y-2">
                                        <h5 className="text-sm font-semibold">
                                          Performance
                                        </h5>
                                        <div className="space-y-1 text-sm">
                                          <div className="flex justify-between">
                                            <span className="text-muted-foreground">
                                              Total Time:
                                            </span>
                                            <span className="font-medium">
                                              {(
                                                (run.timings?.total_ms || 0) /
                                                1000
                                              ).toFixed(1)}
                                              s
                                            </span>
                                          </div>
                                          <div className="flex justify-between">
                                            <span className="text-muted-foreground">
                                              Orchestrator:
                                            </span>
                                            <span className="font-medium">
                                              {(
                                                (run.timings?.orchestrator_ms ||
                                                  0) / 1000
                                              ).toFixed(1)}
                                              s
                                            </span>
                                          </div>
                                          <div className="flex justify-between">
                                            <span className="text-muted-foreground">
                                              Agents (parallel):
                                            </span>
                                            <span className="font-medium">
                                              {(
                                                (run.timings
                                                  ?.parallel_execution_ms ||
                                                  run.timings?.fundamental_ms ||
                                                  0) / 1000
                                              ).toFixed(1)}
                                              s
                                            </span>
                                          </div>
                                          <div className="flex justify-between">
                                            <span className="text-muted-foreground">
                                              CIO:
                                            </span>
                                            <span className="font-medium">
                                              {(
                                                (run.timings?.cio_ms || 0) /
                                                1000
                                              ).toFixed(1)}
                                              s
                                            </span>
                                          </div>
                                        </div>
                                      </div>
                                    </div>

                                    {/* Rationale Preview */}
                                    <div className="mt-4">
                                      <h5 className="text-sm font-semibold mb-2">
                                        Rationale Preview
                                      </h5>
                                      <p className="text-sm text-muted-foreground line-clamp-2">
                                        {stripMarkdown(
                                          run.final_decision?.rationale
                                        ) || "No rationale available"}
                                      </p>
                                      <Button
                                        variant="link"
                                        size="sm"
                                        className="px-0 h-auto text-xs"
                                        onClick={() => setDetailViewRun(run)}
                                      >
                                        View full analysis →
                                      </Button>
                                    </div>
                                  </td>
                                </tr>
                              )}
                            </>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Scenario Comparison */}
              {selectedRuns.size > 0 && (
                <Card>
                  <CardHeader>
                    <CardTitle>Scenario Comparison</CardTitle>
                    <p className="text-sm text-muted-foreground">
                      Comparing {selectedRuns.size} selected run
                      {selectedRuns.size > 1 ? "s" : ""}
                    </p>
                  </CardHeader>
                  <CardContent>
                    {/* Comparison Chart */}
                    <div className="h-64 mb-6">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={comparisonData}>
                          <XAxis
                            dataKey="timestamp"
                            className="text-xs text-muted-foreground"
                          />
                          <YAxis
                            className="text-xs text-muted-foreground"
                            label={{
                              value: "Probability (%)",
                              angle: -90,
                              position: "insideLeft",
                            }}
                          />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: "hsl(var(--card))",
                              border: "1px solid hsl(var(--border))",
                              borderRadius: "6px",
                            }}
                          />
                          <Legend />
                          <Line
                            type="monotone"
                            dataKey="probability"
                            stroke="hsl(var(--primary))"
                            strokeWidth={2}
                            name="Weighted Probability"
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>

                    {/* Side-by-Side Comparison */}
                    <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                      {Array.from(selectedRuns)
                        .slice(0, 3)
                        .map((id) => {
                          const run = filteredHistory.find(
                            (r) => r.run_id === id
                          );
                          if (!run) return null;

                          const DecisionIcon = getDecisionIcon(
                            run.final_decision?.decision || "HOLD"
                          );

                          return (
                            <div
                              key={id}
                              className="rounded-md border p-4 space-y-3"
                            >
                              <div className="flex items-center justify-between">
                                <span className="font-mono text-sm font-semibold">
                                  {run.orchestrator_output?.ticker || "N/A"}
                                </span>
                                <Badge variant="outline">
                                  {run.orchestrator_output?.time_period}
                                </Badge>
                              </div>

                              <div
                                className={`flex items-center gap-2 ${getDecisionColor(
                                  run.final_decision?.decision || ""
                                )}`}
                              >
                                <DecisionIcon className="h-5 w-5" />
                                <span className="text-lg font-bold">
                                  {run.final_decision?.decision}
                                </span>
                              </div>

                              <div className="space-y-1 text-xs">
                                <div className="flex justify-between">
                                  <span className="text-muted-foreground">
                                    Probability:
                                  </span>
                                  <span className="font-medium">
                                    {(
                                      (run.final_decision
                                        ?.weighted_probability || 0) * 100
                                    ).toFixed(1)}
                                    %
                                  </span>
                                </div>
                                <div className="flex justify-between">
                                  <span className="text-muted-foreground">
                                    Confidence:
                                  </span>
                                  <span className="font-medium">
                                    {(
                                      (run.final_decision?.confidence || 0) *
                                      100
                                    ).toFixed(0)}
                                    %
                                  </span>
                                </div>
                                <div className="flex justify-between">
                                  <span className="text-muted-foreground">
                                    ML Baseline:
                                  </span>
                                  <span className="font-medium">
                                    {(
                                      (run.ml_baseline?.prob_positive || 0) *
                                      100
                                    ).toFixed(0)}
                                    %
                                  </span>
                                </div>
                              </div>

                              <Button
                                variant="outline"
                                size="sm"
                                className="w-full"
                                onClick={() => setDetailViewRun(run)}
                              >
                                <Eye className="h-4 w-4 mr-2" />
                                View Details
                              </Button>
                            </div>
                          );
                        })}
                    </div>
                  </CardContent>
                </Card>
              )}
            </>
          )}
        </div>
      </div>

      {/* Detail View Modal */}
      {detailViewRun && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50"
          onClick={() => setDetailViewRun(null)}
        >
          <div
            className="bg-card border rounded-lg shadow-lg max-w-4xl w-full max-h-[90vh] overflow-y-auto m-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="sticky top-0 bg-card border-b p-4 flex items-center justify-between">
              <div>
                <h2 className="text-xl font-bold">
                  Analysis Details - {detailViewRun.orchestrator_output?.ticker}
                </h2>
                <p className="text-sm text-muted-foreground">
                  {detailViewRun.timestamp
                    ? new Date(detailViewRun.timestamp).toLocaleString()
                    : "N/A"}
                </p>
              </div>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setDetailViewRun(null)}
              >
                ✕
              </Button>
            </div>

            <div className="p-6 space-y-6">
              {/* Decision Summary */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Final Decision</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="flex items-center gap-4">
                    <Badge
                      className="text-lg px-4 py-2"
                      variant={
                        detailViewRun.final_decision?.decision === "BUY"
                          ? "success"
                          : detailViewRun.final_decision?.decision === "SELL"
                          ? "destructive"
                          : "secondary"
                      }
                    >
                      {detailViewRun.final_decision?.decision}
                    </Badge>
                    <div className="text-sm">
                      <div>
                        Probability:{" "}
                        <span className="font-bold">
                          {(
                            (detailViewRun.final_decision
                              ?.weighted_probability || 0) * 100
                          ).toFixed(1)}
                          %
                        </span>
                      </div>
                      <div>
                        Confidence:{" "}
                        <span className="font-bold">
                          {(
                            (detailViewRun.final_decision?.confidence || 0) *
                            100
                          ).toFixed(0)}
                          %
                        </span>
                      </div>
                    </div>
                  </div>
                  <div>
                    <h5 className="text-sm font-semibold mb-2">Rationale</h5>
                    <p className="text-sm text-muted-foreground whitespace-pre-line leading-relaxed">
                      {stripMarkdown(detailViewRun.final_decision?.rationale) ||
                        "No rationale available"}
                    </p>
                  </div>
                </CardContent>
              </Card>

              {/* Contributing Factors */}
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                {/* ML Baseline */}
                <Card>
                  <CardHeader>
                    <CardTitle className="text-sm">ML Baseline</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2 text-sm">
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Horizon:</span>
                      <span className="font-medium">
                        {detailViewRun.ml_baseline?.horizon || "N/A"}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">
                        Mean Return:
                      </span>
                      <span className="font-medium">
                        {(
                          (detailViewRun.ml_baseline?.mean_return || 0) * 100
                        ).toFixed(2)}
                        %
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Std Dev:</span>
                      <span className="font-medium">
                        {(
                          (detailViewRun.ml_baseline?.std_dev || 0) * 100
                        ).toFixed(2)}
                        %
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">
                        P(Positive):
                      </span>
                      <span className="font-medium text-primary">
                        {(
                          (detailViewRun.ml_baseline?.prob_positive || 0) * 100
                        ).toFixed(0)}
                        %
                      </span>
                    </div>
                  </CardContent>
                </Card>

                {/* Fundamental */}
                <Card>
                  <CardHeader>
                    <CardTitle className="text-sm">
                      Fundamental Analysis
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2 text-sm">
                    {Array.isArray(detailViewRun.fundamental_output?.output) &&
                      detailViewRun.fundamental_output.output.map(
                        (prob, idx) => (
                          <div key={idx} className="flex justify-between">
                            <span className="text-muted-foreground">
                              {prob.event}:
                            </span>
                            <span className="font-medium">
                              {(prob.probability * 100).toFixed(0)}%
                            </span>
                          </div>
                        )
                      )}
                    {detailViewRun.fundamental_output?.sources_used && (
                      <div className="mt-2 pt-2 border-t">
                        <span className="text-xs text-muted-foreground">
                          Sources:
                        </span>
                        <div className="flex flex-wrap gap-1 mt-1">
                          {Object.entries(
                            detailViewRun.fundamental_output.sources_used
                          ).map(([source, count]) => (
                            <Badge
                              key={source}
                              variant="outline"
                              className="text-xs"
                            >
                              {source}: {count}
                            </Badge>
                          ))}
                        </div>
                      </div>
                    )}
                  </CardContent>
                </Card>

                {/* Sentiment */}
                <Card>
                  <CardHeader>
                    <CardTitle className="text-sm">
                      Sentiment Analysis
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2 text-sm">
                    {Array.isArray(detailViewRun.sentiment_output?.output) &&
                      detailViewRun.sentiment_output.output.map((prob, idx) => (
                        <div key={idx} className="flex justify-between">
                          <span className="text-muted-foreground">
                            {prob.event}:
                          </span>
                          <span className="font-medium">
                            {(prob.probability * 100).toFixed(0)}%
                          </span>
                        </div>
                      ))}
                    {detailViewRun.sentiment_output?.sources_breakdown && (
                      <div className="mt-2 pt-2 border-t">
                        <span className="text-xs text-muted-foreground">
                          Sources:
                        </span>
                        <div className="flex gap-2 mt-1">
                          <Badge variant="outline" className="text-xs">
                            Twitter:{" "}
                            {detailViewRun.sentiment_output.sources_breakdown
                              .twitter || 0}
                          </Badge>
                          <Badge variant="outline" className="text-xs">
                            Reddit:{" "}
                            {detailViewRun.sentiment_output.sources_breakdown
                              .reddit || 0}
                          </Badge>
                        </div>
                      </div>
                    )}
                  </CardContent>
                </Card>
              </div>

              {/* Full Analysis Text */}
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <Card>
                  <CardHeader>
                    <CardTitle className="text-sm">
                      Fundamental Analysis
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <p className="text-sm text-muted-foreground whitespace-pre-line leading-relaxed max-h-64 overflow-y-auto">
                      {detailViewRun.fundamental_output?.analysis ||
                        "No analysis available"}
                    </p>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle className="text-sm">
                      Sentiment Analysis
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <p className="text-sm text-muted-foreground whitespace-pre-line leading-relaxed max-h-64 overflow-y-auto">
                      {detailViewRun.sentiment_output?.analysis ||
                        "No analysis available"}
                    </p>
                  </CardContent>
                </Card>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
