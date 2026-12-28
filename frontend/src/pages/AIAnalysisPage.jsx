import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { motion } from "motion/react";
import {
  Bot,
  CheckCircle2,
  Lightbulb,
  ShieldAlert,
  Sparkles,
  Wrench,
} from "lucide-react";
import DebuggingChatbot from "../components/DebuggingChatbot";
import StatusBadge from "../components/StatusBadge";
import { EmptyState, ErrorBanner, LoadingCard } from "../components/StateFeedback";
import { useLaunchLoop } from "../hooks/useLaunchLoop";
import { getApiErrorMessage } from "../services/apiClient";
import {
  analyzeWorkflowRun,
  fetchAnalysisHistory,
  fetchWorkflowRunLogs,
} from "../services/launchloopApi";
import { MOCK_AI_ANALYSES } from "../services/mockData";
import { formatRelativeTime } from "../utils/formatters";

export default function AIAnalysisPage() {
  const { selectedRepo, backendOnline, usingMockRepos } = useLaunchLoop();
  const [searchParams] = useSearchParams();
  const [runIdInput, setRunIdInput] = useState(searchParams.get("runId") || "");
  const [history, setHistory] = useState([]);
  const [activeAnalysis, setActiveAnalysis] = useState(null);
  const [logData, setLogData] = useState(null);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const paramRunId = searchParams.get("runId");
    if (paramRunId) setRunIdInput(paramRunId);
  }, [searchParams]);

  const loadHistory = async () => {
    if (!selectedRepo) {
      setLoadingHistory(false);
      return;
    }
    setLoadingHistory(true);
    setError("");

    if (!backendOnline || usingMockRepos) {
      setHistory(MOCK_AI_ANALYSES);
      setActiveAnalysis((prev) => prev || MOCK_AI_ANALYSES[0]);
      setLoadingHistory(false);
      return;
    }

    try {
      const res = await fetchAnalysisHistory(selectedRepo.owner, selectedRepo.name, {
        page: 1,
        perPage: 20,
      });
      const items = res.items || [];
      setHistory(items);
      if (items.length > 0) {
        setActiveAnalysis((prev) => prev || items[0]);
      }
    } catch (err) {
      setError(getApiErrorMessage(err));
      setHistory(MOCK_AI_ANALYSES);
      setActiveAnalysis(MOCK_AI_ANALYSES[0]);
    } finally {
      setLoadingHistory(false);
    }
  };

  useEffect(() => {
    setActiveAnalysis(null);
    setLogData(null);
    loadHistory();
  }, [selectedRepo?.full_name, backendOnline, usingMockRepos]);

  useEffect(() => {
    let cancelled = false;
    async function loadLogsForActiveRun() {
      if (!activeAnalysis?.run_id || !selectedRepo || !backendOnline || usingMockRepos) {
        setLogData(null);
        return;
      }
      try {
        const res = await fetchWorkflowRunLogs(
          selectedRepo.owner,
          selectedRepo.name,
          activeAnalysis.run_id
        );
        if (!cancelled) setLogData(res);
      } catch {
        if (!cancelled) setLogData(null);
      }
    }
    loadLogsForActiveRun();
    return () => {
      cancelled = true;
    };
  }, [activeAnalysis?.run_id, selectedRepo?.full_name, backendOnline, usingMockRepos]);

  const handleRunAnalysis = async (e) => {
    e.preventDefault();
    const numericId = Number(runIdInput.trim());
    if (!selectedRepo || !numericId || Number.isNaN(numericId)) {
      setError("Enter a valid numeric GitHub Actions Run ID.");
      return;
    }

    setAnalyzing(true);
    setError("");

    if (!backendOnline || usingMockRepos) {
      const demo = {
        ...MOCK_AI_ANALYSES[0],
        analysis_id: Date.now(),
        run_id: numericId,
        created_at: new Date().toISOString(),
      };
      setActiveAnalysis(demo);
      setHistory((prev) => [demo, ...prev]);
      setAnalyzing(false);
      return;
    }

    try {
      const result = await analyzeWorkflowRun(selectedRepo.owner, selectedRepo.name, numericId);
      setActiveAnalysis(result);
      setHistory((prev) => [result, ...prev.filter((a) => a.analysis_id !== result.analysis_id)]);
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setAnalyzing(false);
    }
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      {/* Trigger Analysis Bar */}
      <form
        onSubmit={handleRunAnalysis}
        className="flex flex-col justify-between gap-4 rounded-xl border border-[#E8E9ED] bg-white p-5 sm:flex-row sm:items-center"
      >
        <div>
          <h2 className="text-lg font-semibold text-[#20232B]">AI Root Cause Analysis</h2>
          <p className="mt-0.5 text-xs text-[#858B98]">
            Diagnose a failed workflow run for{" "}
            <span className="font-medium text-[#20232B]">
              {selectedRepo?.full_name || "selected repository"}
            </span>
            . Suggestions always require human approval.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <input
            type="text"
            value={runIdInput}
            onChange={(e) => setRunIdInput(e.target.value)}
            placeholder="GitHub Run ID (e.g. 9482101)"
            className="w-52 rounded-lg border border-[#E8E9ED] bg-[#F7F8FA] px-3 py-2 font-mono text-xs text-[#20232B] outline-none transition focus:border-[#6879D8] focus:bg-white"
          />
          <button
            type="submit"
            disabled={analyzing}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#6879D8] px-4 py-2 text-xs font-medium text-white transition hover:bg-[#5869C7] disabled:opacity-60"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {analyzing ? "Analyzing..." : "Analyze Run"}
          </button>
        </div>
      </form>

      {error && <ErrorBanner message={error} onRetry={loadHistory} />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* History List */}
        <div className="space-y-3 lg:col-span-1">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#858B98]">
            Analysis History
          </h3>
          {loadingHistory ? (
            <LoadingCard lines={4} />
          ) : history.length === 0 ? (
            <EmptyState
              icon={Bot}
              title="No analysis history"
              description="Enter a workflow Run ID above to run your first diagnosis."
            />
          ) : (
            history.map((item) => {
              const isSelected = activeAnalysis?.analysis_id === item.analysis_id;
              return (
                <button
                  key={item.analysis_id || item.run_id}
                  type="button"
                  onClick={() => setActiveAnalysis(item)}
                  className={`w-full rounded-xl border bg-white p-4 text-left transition ${
                    isSelected
                      ? "border-[#6879D8] ring-1 ring-[#6879D8]/25"
                      : "border-[#E8E9ED] hover:border-[#D4D7DF]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-[#20232B]">
                      {item.analysis?.error_category}
                    </span>
                    <StatusBadge status={item.analysis?.severity} />
                  </div>
                  <p className="mt-1.5 line-clamp-2 text-xs text-[#858B98]">
                    {item.analysis?.root_cause}
                  </p>
                  <div className="mt-2.5 flex items-center justify-between text-[11px] text-[#858B98]">
                    <span className="font-mono">Run #{item.run_id}</span>
                    <span>{formatRelativeTime(item.created_at)}</span>
                  </div>
                </button>
              );
            })
          )}
        </div>

        {/* Active Diagnosis Detail */}
        <div className="lg:col-span-2">
          {analyzing ? (
            <LoadingCard lines={8} />
          ) : !activeAnalysis ? (
            <EmptyState
              icon={Sparkles}
              title="Select an analysis"
              description="Choose a past diagnosis from the left or analyze a new workflow run ID."
            />
          ) : (
            <div className="space-y-5 rounded-xl border border-[#E8E9ED] bg-white p-6">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#E8E9ED] pb-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-semibold text-[#20232B]">
                      {activeAnalysis.analysis?.error_category}
                    </h3>
                    <StatusBadge status={activeAnalysis.analysis?.severity} />
                    <span className="rounded-full border border-[#E8E9ED] bg-[#F7F8FA] px-2.5 py-0.5 text-[11px] font-medium text-[#858B98]">
                      {activeAnalysis.analysis_source === "ai"
                        ? `${activeAnalysis.provider} · ${activeAnalysis.model}`
                        : "Rule-Based Fallback"}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-[#858B98]">
                    {activeAnalysis.repository_full_name} · {activeAnalysis.workflow_name} · Run #
                    {activeAnalysis.run_id}
                  </p>
                </div>

                <div className="text-right">
                  <div className="text-xs font-medium text-[#858B98]">Confidence</div>
                  <div className="text-lg font-semibold text-[#20232B]">
                    {Math.round((activeAnalysis.analysis?.confidence || 0) * 100)}%
                  </div>
                </div>
              </div>

              {/* Root Cause & Explanation */}
              <div className="space-y-3">
                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-[#858B98]">
                    Probable Root Cause
                  </h4>
                  <p className="mt-1 text-sm font-medium text-[#20232B]">
                    {activeAnalysis.analysis?.root_cause}
                  </p>
                </div>

                <div className="rounded-lg border border-[#E8E9ED] bg-[#F7F8FA] p-4">
                  <div className="flex items-center justify-between text-xs text-[#858B98]">
                    <span>Affected Component</span>
                    <span className="font-mono font-medium text-[#20232B]">
                      {activeAnalysis.analysis?.affected_component}
                    </span>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-[#20232B]">
                    {activeAnalysis.analysis?.explanation}
                  </p>
                </div>
              </div>

              {/* Suggested Fixes */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#858B98]">
                    <Wrench className="h-3.5 w-3.5 text-[#6879D8]" />
                    Suggested Fixes
                  </h4>
                  <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#6879D8]">
                    <ShieldAlert className="h-3.5 w-3.5" />
                    Human approval required
                  </span>
                </div>

                {(activeAnalysis.analysis?.suggested_fixes || []).map((fix, idx) => (
                  <div
                    key={idx}
                    className="rounded-lg border border-[#E8E9ED] bg-white p-4"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium text-[#20232B]">{fix.title}</span>
                      <StatusBadge status={fix.risk_level} label={`${fix.risk_level} risk`} />
                    </div>
                    <p className="mt-1 text-xs text-[#858B98]">{fix.description}</p>
                    {fix.steps?.length > 0 && (
                      <ol className="mt-2.5 list-inside list-decimal space-y-1 text-xs text-[#20232B]">
                        {fix.steps.map((step, sIdx) => (
                          <li key={sIdx}>{step}</li>
                        ))}
                      </ol>
                    )}
                  </div>
                ))}
              </div>

              {/* Prevention Tips */}
              {activeAnalysis.analysis?.prevention_tips?.length > 0 && (
                <div className="rounded-lg border border-[#299B70]/25 bg-[#299B70]/5 p-4">
                  <h4 className="flex items-center gap-1.5 text-xs font-semibold text-[#299B70]">
                    <Lightbulb className="h-3.5 w-3.5" />
                    Prevention Tips
                  </h4>
                  <ul className="mt-2 space-y-1 text-xs text-[#20232B]">
                    {activeAnalysis.analysis.prevention_tips.map((tip, idx) => (
                      <li key={idx} className="flex items-start gap-1.5">
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#299B70]" />
                        <span>{tip}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {/* AI Debugging Chatbot */}
          <div className="mt-6">
            <DebuggingChatbot
              activeAnalysis={activeAnalysis}
              logData={logData}
              selectedRepo={selectedRepo}
              backendOnline={backendOnline}
              usingMockRepos={usingMockRepos}
            />
          </div>
        </div>
      </div>
    </motion.div>
  );
}
