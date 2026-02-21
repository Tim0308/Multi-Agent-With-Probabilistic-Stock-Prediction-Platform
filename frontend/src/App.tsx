import { BrowserRouter, Routes, Route } from "react-router-dom";
import { DashboardLayout } from "./components/layout/DashboardLayout";
import { Playground } from "./pages/playground";
import { MLLab } from "./pages/MLLab";
import { AgentExplorer } from "./pages/AgentExplorer";
import { AgentFlow } from "./pages/AgentFlow";
import { History } from "./pages/History";
import { SystemMonitor } from "./pages/SystemMonitor";

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<DashboardLayout />}>
          <Route index element={<Playground />} />
          <Route path="ml-lab" element={<MLLab />} />
          <Route path="agent-explorer" element={<AgentExplorer />} />
          <Route path="agent-flow" element={<AgentFlow />} />
          <Route path="history" element={<History />} />
          <Route path="system-monitor" element={<SystemMonitor />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
