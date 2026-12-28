import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "motion/react";
import {
  Bot,
  ExternalLink,
  FileText,
  GitBranch,
  GitCommit,
  RefreshCw,
} from "lucide-react";
import StatusBadge from "../components/StatusBadge";
import { EmptyState, ErrorBanner, LoadingCard } from "../components/StateFeedback";
import { useLaunchLoop } from "../hooks/useLaunchLoop";
import { getApiErrorMessage } from "../services/apiClient";
import {
  fetchWorkflowRunLogs,
  fetchWorkflowRuns,
  fetchWorkflows,
} from "../services/launchloopApi";
import { MOCK_WORKFLOW_RUNS } from "../services/mockData";
import { formatDuration, formatRelativeTime, shortSha } from "../utils/formatters";

const FILTERS = [
  { id: "all", label: "All Runs" },
  { id: "failed", label: "Failed" },
  { id: "success", label: "Success" },
  { id: "in_progress", label: "Running" },
  { id: "cancelled", label: "Cancelled" },
];

export default function PipelinesPage() {
  const { selectedRepo, backendOnline, usingMockRepos } = useLaunchLoop();
  const [runs, setRuns] = useState([]);
  const [workflows, setWorkflows] = useState([]);
  const [filter, setFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedLogs, setSelectedLogs] = useState(null);
  const [logsLoading, setLogsLoading] = useState(false);
  const navigate = useNavigate();

  const loadPipelines = async () => {
    if (!selectedRepo) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");

    if (!backendOnline || usingMockRepos) {
      setRuns(MOCK_WORKFLOW_RUNS);
      setWorkflows([]);
      setLoading(false);
      return;
    }

    try {
      const [runsRes, wfRes] = await Promise.all([
        fetchWorkflowRuns(selectedRepo.owner, selectedRepo.name, { page: 1, perPage: 30 }),
        fetchWorkflows(selectedRepo.owner, selectedRepo.name, { page: 1, perPage: 20 }).catch(
          () => ({ items: [] })
        ),
      ]);
      setRuns(runsRes.items || []);
      setWorkflows(wfRes.items || []);
    } catch (err) {
      setError(getApiErrorMessage(err));
      setRuns(MOCK_WORKFLOW_RUNS);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setSelectedLogs(null);
    loadPipelines();
  }, [selectedRepo?.full_name, backendOnline, usingMockRepos]);

  const filteredRuns = useMemo(() => {
    if (filter === "all") return runs;
    return runs.filter((r) => r.outcome_category === filter);
  }, [runs, filter]);

  const handleInspectLogs = async (run) => {
    if (!selectedRepo) return;
    setLogsLoading(true);
    setSelectedLogs(null);

    if (!backendOnline || usingMockRepos) {
      setSelectedLogs({
        run_id: run.run_id,
        logs_available: true,
        evidence_sufficient: run.is_failed,
        detected_categories: run.is_failed ? ["Dependency Error"] : [],
        relevant_excerpt: run.is_failed
          ? "=== 1_pytest.txt ===\nModuleNotFoundError: No module named 'pydantic_settings'\nProcess completed with exit code 1."
          : "All steps completed cleanly.",
      });
      setLogsLoading(false);
      return;
    }

    try {
      const logRes = await fetchWorkflowRunLogs(selectedRepo.owner, selectedRepo.name, run.run_id);
      setSelectedLogs(logRes);
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setLogsLoading(false);
    }
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      {/* Controls */}
      <div className="flex flex-col justify-between gap-4 rounded-xl border border-[#E8E9ED] bg-white p-5 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-lg font-semibold text-[#20232B]">
            Pipelines {selectedRepo ? `— ${selectedRepo.full_name}` : ""}
          </h2>
          <p className="mt-0.5 text-xs text-[#858B98]">
            {workflows.length > 0
              ? `${workflows.length} workflow definition(s) active`
              : "Inspect GitHub Actions workflow runs and extract failure logs"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setFilter(f.id)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                filter === f.id
                  ? "bg-[#191B22] text-white"
                  : "border border-[#E8E9ED] bg-[#F7F8FA] text-[#858B98] hover:text-[#20232B]"
              }`}
            >
              {f.label}
            </button>
          ))}
          <button
            type="button"
            onClick={loadPipelines}
            className="inline-flex items-center gap-1 rounded-lg border border-[#E8E9ED] bg-white px-3 py-1.5 text-xs font-medium text-[#20232B] hover:bg-[#F7F8FA]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadPipelines} />}

      {/* Runs Table */}
      {loading ? (
        <LoadingCard lines={6} />
      ) : filteredRuns.length === 0 ? (
        <EmptyState
          icon={GitBranch}
          title="No matching workflow runs"
          description="Try switching the status filter or selecting a different repository."
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-[#E8E9ED] bg-white">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-[#E8E9ED] text-xs font-medium text-[#858B98]">
                  <th className="px-6 py-3">Workflow</th>
                  <th className="px-4 py-3">Branch & Commit</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Duration</th>
                  <th className="px-4 py-3">Triggered</th>
                  <th className="px-6 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E8E9ED]">
                {filteredRuns.map((run) => (
                  <tr key={run.run_id} className="transition hover:bg-[#F7F8FA]/70">
                    <td className="px-6 py-3.5">
                      <div className="font-medium text-[#20232B]">{run.workflow_name}</div>
                      <div className="text-xs text-[#858B98]">
                        Run #{run.run_number || run.run_id}
                        {run.commit_message ? ` · ${run.commit_message}` : ""}
                      </div>
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="inline-flex items-center gap-1 rounded bg-[#F7F8FA] px-2 py-0.5 font-mono text-xs text-[#20232B]">
                          <GitBranch className="h-3 w-3 text-[#858B98]" />
                          {run.branch || "—"}
                        </span>
                        <span className="inline-flex items-center gap-1 font-mono text-xs text-[#858B98]">
                          <GitCommit className="h-3 w-3" />
                          {shortSha(run.commit_sha)}
                        </span>
                      </div>
                    </td>
                    <td className="px-4 py-3.5">
                      <StatusBadge status={run.outcome_category} />
                    </td>
                    <td className="px-4 py-3.5 text-xs text-[#858B98]">
                      {formatDuration(run.duration_seconds)}
                    </td>
                    <td className="px-4 py-3.5 text-xs text-[#858B98]">
                      {formatRelativeTime(run.created_at)}
                    </td>
                    <td className="px-6 py-3.5">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => handleInspectLogs(run)}
                          className="inline-flex items-center gap-1 rounded-lg border border-[#E8E9ED] bg-white px-2.5 py-1 text-xs font-medium text-[#20232B] transition hover:bg-[#F7F8FA]"
                        >
                          <FileText className="h-3.5 w-3.5" />
                          Logs
                        </button>
                        <button
                          type="button"
                          onClick={() => navigate(`/analysis?runId=${run.run_id}`)}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#6879D8] px-2.5 py-1 text-xs font-medium text-white transition hover:bg-[#5869C7]"
                        >
                          <Bot className="h-3.5 w-3.5" />
                          Analyze
                        </button>
                        <a
                          href={run.html_url}
                          target="_blank"
                          rel="noreferrer"
                          className="rounded-lg border border-[#E8E9ED] p-1 text-[#858B98] hover:text-[#20232B]"
                          title="Open on GitHub"
                        >
                          <ExternalLink className="h-3.5 w-3.5" />
                        </a>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Log Excerpt Drawer */}
      {(logsLoading || selectedLogs) && (
        <div className="rounded-xl border border-[#E8E9ED] bg-white p-5">
          {logsLoading ? (
            <LoadingCard lines={4} />
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <FileText className="h-4 w-4 text-[#6879D8]" />
                  <h3 className="text-sm font-semibold text-[#20232B]">
                    Extracted Log Excerpt — Run #{selectedLogs.run_id}
                  </h3>
                </div>
                <div className="flex items-center gap-2">
                  {(selectedLogs.detected_categories || []).map((cat) => (
                    <StatusBadge key={cat} status="failed" label={cat} />
                  ))}
                </div>
              </div>
              <pre className="max-h-72 overflow-auto rounded-lg bg-[#191B22] p-4 font-mono text-xs leading-relaxed text-[#E8E9ED]">
                {selectedLogs.relevant_excerpt ||
                  selectedLogs.message ||
                  "No log excerpt available for this workflow run."}
              </pre>
            </div>
          )}
        </div>
      )}
    </motion.div>
  );
}
