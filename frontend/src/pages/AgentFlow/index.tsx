import { useState } from "react";
import { Header } from "../../components/layout/Header";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "../../components/ui/card";
import { Badge } from "../../components/ui/badge";
import {
  Brain,
  TrendingUp,
  MessageSquare,
  FlaskConical,
  Database,
  ArrowRight,
  ArrowDown,
  Cpu,
  Sparkles,
  BarChart3,
  FileText,
  Globe,
  Users,
  Zap,
  CheckCircle2,
  Info,
} from "lucide-react";
import {
  Popover,
  PopoverTrigger,
  PopoverContent,
} from "../../components/ui/popover";

interface AgentNode {
  id: string;
  name: string;
  description: string;
  icon: React.ElementType;
  color: string;
  bgColor: string;
  borderColor: string;
  inputs: string[];
  outputs: string[];
  details: string[];
}

const agents: AgentNode[] = [
  {
    id: "orchestrator",
    name: "Orchestrator Agent",
    description:
      "Receives user queries, refines them, and coordinates the analysis workflow across specialized agents.",
    icon: Brain,
    color: "text-purple-600 dark:text-purple-400",
    bgColor: "from-purple-500/20 to-purple-500/5",
    borderColor: "border-purple-500/40",
    inputs: ["User Query", "Ticker", "Horizon", "Date"],
    outputs: ["Refined Query", "Agent Tasks", "Final Report"],
    details: [
      "Parses natural language queries",
      "Determines analysis type needed",
      "Dispatches to specialized agents",
      "Aggregates results into final report",
    ],
  },
  {
    id: "fundamental",
    name: "Fundamental Agent",
    description:
      "Analyzes company financials, earnings, valuations, and market metrics to assess intrinsic value.",
    icon: FlaskConical,
    color: "text-blue-600 dark:text-blue-400",
    bgColor: "from-blue-500/20 to-blue-500/5",
    borderColor: "border-blue-500/40",
    inputs: ["Ticker", "Date Range", "Query Context"],
    outputs: ["Financial Analysis", "Valuation Metrics", "Growth Indicators"],
    details: [
      "P/E ratio & valuation analysis",
      "Revenue & earnings trends",
      "Balance sheet health",
      "Competitive positioning",
    ],
  },
  {
    id: "sentiment",
    name: "Sentiment Agent",
    description:
      "Monitors social media, news, and market sentiment to gauge investor psychology and momentum.",
    icon: MessageSquare,
    color: "text-blue-600 dark:text-blue-400",
    bgColor: "from-blue-500/20 to-blue-500/5",
    borderColor: "border-green-500/40",
    inputs: ["Ticker", "Date Range", "Query Context"],
    outputs: ["Sentiment Score", "Trend Analysis", "Key Topics"],
    details: [
      "Twitter/X sentiment analysis",
      "Reddit discussion monitoring",
      "News headline sentiment",
      "Momentum indicators",
    ],
  },
  {
    id: "cio",
    name: "CIO Agent",
    description:
      "Synthesizes all analyses into a cohesive investment thesis with actionable recommendations.",
    icon: TrendingUp,
    color: "text-amber-600 dark:text-amber-400",
    bgColor: "from-amber-500/20 to-amber-500/5",
    borderColor: "border-amber-500/40",
    inputs: ["Fundamental Analysis", "Sentiment Analysis", "ML Predictions"],
    outputs: ["Investment Thesis", "Risk Assessment", "Recommendation"],
    details: [
      "Cross-validates agent findings",
      "Weighs conflicting signals",
      "Assigns confidence levels",
      "Provides actionable guidance",
    ],
  },
];

const dataSources = [
  {
    name: "Market Data",
    icon: BarChart3,
    description: "Price & Volume",
  },
  { name: "Earnings", icon: FileText, description: "Quarterly financials" },
  { name: "News", icon: Globe, description: "Headlines & articles" },
  { name: "Social", icon: Users, description: "Twitter, Reddit" },
  { name: "LSTM Model", icon: Cpu, description: "Price predictions" },
];

function AgentCard({
  agent,
  isActive,
  onClick,
}: {
  agent: AgentNode;
  isActive: boolean;
  onClick: () => void;
}) {
  return (
    <Card
      className={`cursor-pointer transition-all duration-300 hover:shadow-lg ${
        isActive
          ? `ring-2 ring-offset-2 ${agent.borderColor} ring-offset-background`
          : "hover:scale-[1.02]"
      }`}
      onClick={onClick}
    >
      <CardContent
        className={`p-6 bg-gradient-to-br ${agent.bgColor} rounded-lg`}
      >
        <div className="flex items-start gap-4">

          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-1">
              <h3 className="font-semibold text-foreground truncate">
                {agent.name}
              </h3>
              <Popover>
                <PopoverTrigger asChild>
                  <button className="text-muted-foreground hover:text-foreground transition-colors">
                    <Info className="h-4 w-4" />
                  </button>
                </PopoverTrigger>
                <PopoverContent align="start" className="w-72">
                  <div className="space-y-3">
                    <div>
                      <h4 className="font-semibold text-sm">{agent.name}</h4>
                      <p className="text-xs text-muted-foreground mt-1">
                        {agent.description}
                      </p>
                    </div>
                    <div className="space-y-2">
                      <div>
                        <p className="text-xs font-medium">Capabilities:</p>
                        <ul className="mt-1 space-y-1">
                          {agent.details.map((detail, i) => (
                            <li
                              key={i}
                              className="text-xs text-muted-foreground flex items-center gap-1.5"
                            >
                              <CheckCircle2 className="h-3 w-3 text-green-500" />
                              {detail}
                            </li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  </div>
                </PopoverContent>
              </Popover>
            </div>
          </div>
        </div>

        <div className="mt-4 space-y-3">
          <div>
            <p className="text-xs font-medium text-muted-foreground mb-1.5">
              Inputs
            </p>
            <div className="flex flex-wrap gap-1">
              {agent.inputs.map((input) => (
                <Badge
                  key={input}
                  variant="secondary"
                  className="text-xs font-normal"
                >
                  {input}
                </Badge>
              ))}
            </div>
          </div>
          <div>
            <p className="text-xs font-medium text-muted-foreground mb-1.5">
              Outputs
            </p>
            <div className="flex flex-wrap gap-1">
              {agent.outputs.map((output) => (
                <Badge
                  key={output}
                  variant="outline"
                  className="text-xs font-normal"
                >
                  {output}
                </Badge>
              ))}
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function FlowArrow({ direction = "right" }: { direction?: "right" | "down" }) {
  return (
    <div className="flex items-center justify-center">
      {direction === "right" ? (
        <div className="flex items-center gap-1 text-muted-foreground">
          <div className="h-0.5 w-8 bg-gradient-to-r from-muted-foreground/20 to-muted-foreground/60 rounded" />
          <ArrowRight className="h-5 w-5" />
        </div>
      ) : (
        <div className="flex flex-col items-center gap-1 text-muted-foreground py-2">
          <div className="w-0.5 h-6 bg-gradient-to-b from-muted-foreground/20 to-muted-foreground/60 rounded" />
          <ArrowDown className="h-5 w-5" />
        </div>
      )}
    </div>
  );
}

export function AgentFlow() {
  const [activeAgent, setActiveAgent] = useState<string | null>("orchestrator");

  return (
    <div className="flex h-full flex-col">
      <Header
        title="Agent Flow"
        description="Visualize how our multi-agent system processes investment queries"
      />

      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-7xl space-y-8">
          {/* System Overview */}
          <Card>
            <CardHeader>
              <div className="flex items-center gap-3">
                <div className="rounded-lg bg-gradient-to-br from-primary/20 to-primary/5 p-2">
                  <Sparkles className="h-5 w-5 text-primary" />
                </div>
                <div>
                  <CardTitle>Multi-Agent Architecture</CardTitle>
                  <CardDescription>
                    Our system uses specialized AI agents that collaborate to
                    provide comprehensive investment analysis
                  </CardDescription>
                </div>
              </div>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
                {dataSources.map((source) => (
                  <div
                    key={source.name}
                    className="flex items-center gap-2 rounded-lg border bg-muted/30 p-3"
                  >
                    <source.icon className="h-4 w-4 text-muted-foreground" />
                    <div>
                      <p className="text-sm font-medium">{source.name}</p>
                      <p className="text-xs text-muted-foreground">
                        {source.description}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>

          {/* Flow Diagram */}
          <div className="space-y-6">
            <div className="flex items-center gap-2">
              <Zap className="h-5 w-5 text-primary" />
              <h2 className="text-lg font-semibold">Analysis Pipeline</h2>
            </div>

            {/* Desktop Flow - Horizontal */}
            <div className="hidden lg:block">
              <div className="flex items-center gap-4">
                {/* User Input */}
                <div className="flex flex-col items-center justify-center">
                  <div className="rounded-xl border-2 border-dashed border-muted-foreground/30 p-4 text-center">
                    <Database className="h-8 w-8 mx-auto text-muted-foreground mb-2" />
                    <p className="text-sm font-medium">User Query</p>
                    <p className="text-xs text-muted-foreground mt-1">
                      "Will NVDA rise 5%?"
                    </p>
                  </div>
                </div>

                <FlowArrow direction="right" />

                {/* Orchestrator */}
                <div className="w-64 flex-shrink-0">
                  <AgentCard
                    agent={agents[0]}
                    isActive={activeAgent === agents[0].id}
                    onClick={() => setActiveAgent(agents[0].id)}
                  />
                </div>

                <FlowArrow direction="right" />

                {/* Parallel Agents - stacked vertically */}
                <div className="flex flex-col gap-3 w-64 flex-shrink-0">
                  <AgentCard
                    agent={agents[1]}
                    isActive={activeAgent === agents[1].id}
                    onClick={() => setActiveAgent(agents[1].id)}
                  />
                  <AgentCard
                    agent={agents[2]}
                    isActive={activeAgent === agents[2].id}
                    onClick={() => setActiveAgent(agents[2].id)}
                  />
                </div>

                <FlowArrow direction="right" />

                {/* CIO Agent */}
                <div className="w-64 flex-shrink-0">
                  <AgentCard
                    agent={agents[3]}
                    isActive={activeAgent === agents[3].id}
                    onClick={() => setActiveAgent(agents[3].id)}
                  />
                </div>

                <FlowArrow direction="right" />

                {/* Output */}
                <div className="flex flex-col items-center justify-center">
                  <div className="rounded-xl border-2 border-primary/40 bg-gradient-to-br from-primary/10 to-primary/5 p-4 text-center">
                    <TrendingUp className="h-8 w-8 mx-auto text-primary mb-2" />
                    <p className="text-sm font-medium">Investment Report</p>
                    <p className="text-xs text-muted-foreground mt-1">
                      Analysis + Recommendation
                    </p>
                  </div>
                </div>
              </div>
            </div>

            {/* Mobile/Tablet Flow - Vertical */}
            <div className="lg:hidden space-y-4">
              {/* User Input */}
              <div className="flex justify-center">
                <div className="rounded-xl border-2 border-dashed border-muted-foreground/30 p-4 text-center w-full max-w-sm">
                  <Database className="h-8 w-8 mx-auto text-muted-foreground mb-2" />
                  <p className="text-sm font-medium">User Query</p>
                  <p className="text-xs text-muted-foreground mt-1">
                    "Will NVDA rise 5% in 14 days?"
                  </p>
                </div>
              </div>

              <FlowArrow direction="down" />

              {/* Orchestrator */}
              <AgentCard
                agent={agents[0]}
                isActive={activeAgent === agents[0].id}
                onClick={() => setActiveAgent(agents[0].id)}
              />

              <FlowArrow direction="down" />

              {/* Parallel Agents */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <AgentCard
                  agent={agents[1]}
                  isActive={activeAgent === agents[1].id}
                  onClick={() => setActiveAgent(agents[1].id)}
                />
                <AgentCard
                  agent={agents[2]}
                  isActive={activeAgent === agents[2].id}
                  onClick={() => setActiveAgent(agents[2].id)}
                />
              </div>

              <FlowArrow direction="down" />

              {/* CIO Agent */}
              <AgentCard
                agent={agents[3]}
                isActive={activeAgent === agents[3].id}
                onClick={() => setActiveAgent(agents[3].id)}
              />

              <FlowArrow direction="down" />

              {/* Output */}
              <div className="flex justify-center">
                <div className="rounded-xl border-2 border-primary/40 bg-gradient-to-br from-primary/10 to-primary/5 p-4 text-center w-full max-w-sm">
                  <TrendingUp className="h-8 w-8 mx-auto text-primary mb-2" />
                  <p className="text-sm font-medium">Investment Report</p>
                  <p className="text-xs text-muted-foreground mt-1">
                    Analysis + Recommendation
                  </p>
                </div>
              </div>
            </div>
          </div>

          {/* Legend */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base">How It Works</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                <div className="space-y-2">
                  <div className="flex items-center gap-2">
                    <div className="h-8 w-8 rounded-lg bg-purple-500/20 flex items-center justify-center">
                      <span className="text-sm font-bold text-purple-600">
                        1
                      </span>
                    </div>
                    <h4 className="font-medium">Query Processing</h4>
                  </div>
                  <p className="text-sm text-muted-foreground pl-10">
                    The Orchestrator receives your query, extracts key
                    parameters (ticker, timeframe, intent), and routes to
                    appropriate agents.
                  </p>
                </div>

                <div className="space-y-2">
                  <div className="flex items-center gap-2">
                    <div className="h-8 w-8 rounded-lg bg-blue-500/20 flex items-center justify-center">
                      <span className="text-sm font-bold text-blue-600">2</span>
                    </div>
                    <h4 className="font-medium">Parallel Analysis</h4>
                  </div>
                  <p className="text-sm text-muted-foreground pl-10">
                    Specialized agents work simultaneously—Fundamental analyzes
                    financials while Sentiment monitors market psychology.
                  </p>
                </div>

                <div className="space-y-2">
                  <div className="flex items-center gap-2">
                    <div className="h-8 w-8 rounded-lg bg-amber-500/20 flex items-center justify-center">
                      <span className="text-sm font-bold text-amber-600">
                        3
                      </span>
                    </div>
                    <h4 className="font-medium">Synthesis & Report</h4>
                  </div>
                  <p className="text-sm text-muted-foreground pl-10">
                    The CIO Agent synthesizes all findings, resolves conflicts,
                    and produces a cohesive investment recommendation.
                  </p>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Agent Details */}
          {activeAgent && (
            <Card className="animate-in fade-in slide-in-from-bottom-2 duration-300">
              <CardHeader>
                <CardTitle className="text-base">
                  Selected: {agents.find((a) => a.id === activeAgent)?.name}
                </CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-muted-foreground">
                  {agents.find((a) => a.id === activeAgent)?.description}
                </p>
                <div className="mt-4 grid grid-cols-2 md:grid-cols-4 gap-4">
                  {agents
                    .find((a) => a.id === activeAgent)
                    ?.details.map((detail, i) => (
                      <div key={i} className="flex items-center gap-2 text-sm">
                        <CheckCircle2 className="h-4 w-4 text-green-500 flex-shrink-0" />
                        <span>{detail}</span>
                      </div>
                    ))}
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
