import { Link, useLocation } from "react-router-dom";
import {
  LayoutDashboard,
  FlaskConical,
  Network,
  History,
  Workflow,
} from "lucide-react";
import { cn } from "../../utils/cn";

const navigation = [
  { name: "Playground", href: "/", icon: LayoutDashboard },
  { name: "ML Lab", href: "/ml-lab", icon: FlaskConical },
  { name: "Agent Lab", href: "/agent-explorer", icon: Network },
  { name: "Agent Flow", href: "/agent-flow", icon: Workflow },
  { name: "History", href: "/history", icon: History },
];

export function Sidebar() {
  const location = useLocation();

  return (
    <div className="flex h-full w-64 flex-col border-r bg-card">
      <div className="flex h-16 items-center border-b px-6">
        <h1 className="text-xl font-bold bg-gradient-to-r from-primary to-primary/70 bg-clip-text text-transparent">
          CIO Dashboard
        </h1>
      </div>
      <nav className="flex-1 space-y-1 px-3 py-4">
        {navigation.map((item) => {
          const isActive = location.pathname === item.href;
          return (
            <Link
              key={item.name}
              to={item.href}
              className={cn(
                "group flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-all",
                isActive
                  ? "bg-primary text-primary-foreground shadow-sm"
                  : "text-muted-foreground hover:bg-accent hover:text-accent-foreground"
              )}
            >
              <item.icon
                className={cn("h-5 w-5", isActive && "text-primary-foreground")}
              />
              <span>{item.name}</span>
            </Link>
          );
        })}
      </nav>
      <div className="border-t p-4">
        <div className="rounded-lg bg-muted p-3">
          <p className="text-xs font-medium text-muted-foreground">
            Interactive CIO Playground
          </p>
          <p className="mt-1 text-xs text-muted-foreground/80">
            AI-powered investment analysis
          </p>
        </div>
      </div>
    </div>
  );
}
