import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { LaunchLoopProvider } from "./hooks/useLaunchLoop";
import AppLayout from "./layouts/AppLayout";
import ActivityLogsPage from "./pages/ActivityLogsPage";
import AIAnalysisPage from "./pages/AIAnalysisPage";
import ApprovalsPage from "./pages/ApprovalsPage";
import DashboardPage from "./pages/DashboardPage";
import PipelinesPage from "./pages/PipelinesPage";
import RepositoriesPage from "./pages/RepositoriesPage";
import SettingsPage from "./pages/SettingsPage";

export default function App() {
  return (
    <LaunchLoopProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<AppLayout />}>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/repositories" element={<RepositoriesPage />} />
            <Route path="/pipelines" element={<PipelinesPage />} />
            <Route path="/analysis" element={<AIAnalysisPage />} />
            <Route path="/approvals" element={<ApprovalsPage />} />
            <Route path="/activity" element={<ActivityLogsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </LaunchLoopProvider>
  );
}
