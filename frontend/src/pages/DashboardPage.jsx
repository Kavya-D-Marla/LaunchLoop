import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "motion/react";
import {
  Activity,
  ArrowUpRight,
  Bot,
  CheckCircle2,
  GitBranch,
  GitCommit,
  Sparkles,
  TrendingUp,
  XCircle,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import AnimatedCounter from "../components/AnimatedCounter";
import StatusBadge from "../components/StatusBadge";
import { EmptyState, ErrorBanner, LoadingCard } from "../components/StateFeedback";
import { useLaunchLoop } from "../hooks/useLaunchLoop";
import { getApiErrorMessage } from "../services/apiClient";
import { fetchAnalysisHistory, fetchWorkflowRuns } from "../services/launchloopApi";
import {
  MOCK_AI_ANALYSES,
  MOCK_PIPELINE_CHART_SERIES,
  MOCK_WORKFLOW_RUNS,
} from "../services/mockData";
import { formatDuration, formatRelativeTime, shortSha } from "../utils/formatters";

const containerVariants = {
  hidden: { opacity: 0 },
  visible: {
    opacity: 1,
    transition: { staggerChildren: 0.06 },
  },
};

const itemVariants = {
  hidden: { opacity: 0, y: 10 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.35, ease: [0.22, 1, 0.36, 1] } },
};

export default function DashboardPage() {
  const { selectedRepo, backendOnline, usingMockRepos, health } = useLaunchLoop();
  const [runs, setRuns] = useState([]);
  const [analyses, setAnalyses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [usingMockRuns, setUsingMockRuns] = useState(false);

  const loadDashboard = async () => {
    if (!selectedRepo) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");

    if (!backendOnline || usingMockRepos) {
      setRuns(MOCK_WORKFLOW_RUNS);
      setAnalyses(MOCK_AI_ANALYSES);
      setUsingMockRuns(true);
      setLoading(false);
      return;
    }

    try {
      const [runsRes, historyRes] = await Promise.all([
        fetchWorkflowRuns(selectedRepo.owner, selectedRepo.name, { page: 1, perPage: 20 }),
        fetchAnalysisHistory(selectedRepo.owner, selectedRepo.name, { page: 1, perPage: 5 }).catch(
          () => ({ items: [] })
        ),
      ]);
      setRuns(runsRes.items || []);
      setAnalyses(historyRes.items || []);
      setUsingMockRuns(false);
    } catch (err) {
      setError(getApiErrorMessage(err));
      setRuns(MOCK_WORKFLOW_RUNS);
      setAnalyses(MOCK_AI_ANALYSES);
      setUsingMockRuns(true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboard();
  }, [selectedRepo?.full_name, backendOnline, usingMockRepos]);

  const stats = useMemo(() => {
    const total = runs.length;
    const success = runs.filter((r) => r.outcome_category === "success").length;
    const failed = runs.filter((r) => r.outcome_category === "failed" || r.is_failed).length;
    const completed = success + failed;
    const successRate = completed > 0 ? (success / completed) * 100 : 0;
    return { total, success, failed, successRate };
  }, [runs]);

  const chartData = useMemo(() => {
    if (usingMockRuns || runs.length === 0) {
      return MOCK_PIPELINE_CHART_SERIES;
    }
    const grouped = new Map();
    const dayFmt = new Intl.DateTimeFormat("en-US", { weekday: "short" });
    runs.forEach((run) => {
      const dt = run.created_at ? new Date(run.created_at) : new Date();
      const label = dayFmt.format(dt);
      const current = grouped.get(label) || { day: label, success: 0, failed: 0 };
      if (run.outcome_category === "success") current.success += 1;
      if (run.outcome_category === "failed" || run.is_failed) current.failed += 1;
      grouped.set(label, current);
    });
    return Array.from(grouped.values()).reverse();
  }, [runs, usingMockRuns]);

  const statCards = [
    {
      label: "Total Pipeline Runs",
      value: stats.total,
      suffix: "",
      decimals: 0,
      icon: Activity,
      accent: "text-[#6879D8]",
      bg: "bg-[#6879D8]/10",
      subtext: selectedRepo ? `Tracking ${selectedRepo.full_name}` : "Select a repository",
    },
    {
      label: "Successful Pipelines",
      value: stats.success,
      suffix: "",
      decimals: 0,
      icon: CheckCircle2,
      accent: "text-[#299B70]",
      bg: "bg-[#299B70]/10",
      subtext: "Cleanly completed workflows",
    },
    {
      label: "Failed Pipelines",
      value: stats.failed,
      suffix: "",
      decimals: 0,
      icon: XCircle,
      accent: "text-[#D65C5C]",
      bg: "bg-[#D65C5C]/10",
      subtext: "Ready for AI root cause analysis",
    },
    {
      label: "Pipeline Success Rate",
      value: stats.successRate,
      suffix: "%",
      decimals: 1,
      icon: TrendingUp,
      accent: "text-[#20232B]",
      bg: "bg-[#F7F8FA]",
      subtext: "Completed run pass ratio",
    },
  ];

  return (
    <motion.div
      variants={containerVariants}
      initial="hidden"
      animate="visible"
      className="space-y-6"
    >
      {/* Welcome & Live Monitoring Header */}
      <motion.section
        variants={itemVariants}
        className="flex flex-col justify-between gap-4 rounded-xl border border-[#E8E9ED] bg-white p-6 sm:flex-row sm:items-center"
      >
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-xl font-semibold tracking-tight text-[#20232B]">
              Welcome back to LaunchLoop
            </h2>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#E8E9ED] bg-[#F7F8FA] px-2.5 py-0.5 text-xs font-medium text-[#20232B]">
              <span className="relative flex h-2 w-2">
                <motion.span
                  animate={{ scale: [1, 1.9, 1], opacity: [0.8, 0, 0.8] }}
                  transition={{ duration: 2, repeat: Infinity, ease: "easeInOut" }}
                  className={`absolute inline-flex h-full w-full rounded-full ${
                    backendOnline ? "bg-[#299B70]" : "bg-[#6879D8]"
                  }`}
                />
                <span
                  className={`relative inline-flex h-2 w-2 rounded-full ${
                    backendOnline ? "bg-[#299B70]" : "bg-[#6879D8]"
                  }`}
                />
              </span>
              {backendOnline ? "Monitoring Active" : "Demo Monitoring"}
            </span>
          </div>
          <p className="mt-1 text-sm text-[#858B98]">
            Monitor GitHub Actions executions, diagnose failures with{" "}
            <span className="font-medium text-[#20232B]">
              {health?.llm_configured ? `${health.llm_provider} AI` : "AI + Rule-Based Fallback"}
            </span>
            , and review fixes before any deployment.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <Link
            to="/pipelines"
            className="rounded-lg border border-[#E8E9ED] bg-white px-3.5 py-2 text-xs font-medium text-[#20232B] transition hover:bg-[#F7F8FA]"
          >
            View Pipelines
          </Link>
          <Link
            to="/analysis"
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#6879D8] px-3.5 py-2 text-xs font-medium text-white transition hover:bg-[#5869C7]"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Run AI Diagnosis
          </Link>
        </div>
      </motion.section>

      {error && <ErrorBanner message={error} onRetry={loadDashboard} />}

      {/* KPI Metrics */}
      {loading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <LoadingCard key={i} lines={2} />
          ))}
        </div>
      ) : (
        <motion.section
          variants={itemVariants}
          className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
        >
          {statCards.map((card) => {
            const Icon = card.icon;
            return (
              <motion.div
                key={card.label}
                whileHover={{ y: -2, transition: { duration: 0.18 } }}
                className="rounded-xl border border-[#E8E9ED] bg-white p-5 transition-shadow hover:shadow-sm"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-[#858B98]">{card.label}</span>
                  <div className={`flex h-8 w-8 items-center justify-center rounded-lg ${card.bg}`}>
                    <Icon className={`h-4 w-4 ${card.accent}`} />
                  </div>
                </div>
                <div className="mt-3 text-2xl font-semibold tracking-tight text-[#20232B]">
                  <AnimatedCounter
                    value={card.value}
                    suffix={card.suffix}
                    decimals={card.decimals}
                  />
                </div>
                <p className="mt-1 truncate text-xs text-[#858B98]">{card.subtext}</p>
              </motion.div>
            );
          })}
        </motion.section>
      )}

      {/* Chart + Recent AI Insights */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Pipeline Activity Chart */}
        <motion.section
          variants={itemVariants}
          className="rounded-xl border border-[#E8E9ED] bg-white p-6 lg:col-span-2"
        >
          <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-[#20232B]">Pipeline Activity</h3>
              <p className="text-xs text-[#858B98]">
                Successful vs. failed workflow executions
              </p>
            </div>
            <div className="flex items-center gap-4 text-xs text-[#858B98]">
              <span className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#299B70]" />
                Success
              </span>
              <span className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#D65C5C]" />
                Failed
              </span>
            </div>
          </div>

          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} barGap={6}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E8E9ED" vertical={false} />
                <XAxis
                  dataKey="day"
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: "#858B98", fontSize: 12 }}
                />
                <YAxis
                  allowDecimals={false}
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: "#858B98", fontSize: 12 }}
                />
                <Tooltip
                  cursor={{ fill: "#F7F8FA" }}
                  contentStyle={{
                    backgroundColor: "#FFFFFF",
                    borderColor: "#E8E9ED",
                    borderRadius: "10px",
                    fontSize: "12px",
                    color: "#20232B",
                  }}
                />
                <Bar
                  dataKey="success"
                  name="Success"
                  fill="#299B70"
                  radius={[5, 5, 0, 0]}
                  animationDuration={750}
                />
                <Bar
                  dataKey="failed"
                  name="Failed"
                  fill="#D65C5C"
                  radius={[5, 5, 0, 0]}
                  animationDuration={900}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </motion.section>

        {/* Recent AI Insights */}
        <motion.section
          variants={itemVariants}
          className="flex flex-col rounded-xl border border-[#E8E9ED] bg-white p-6"
        >
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Bot className="h-4 w-4 text-[#6879D8]" />
              <h3 className="text-sm font-semibold text-[#20232B]">Recent AI Insights</h3>
            </div>
            <Link
              to="/analysis"
              className="text-xs font-medium text-[#6879D8] hover:underline"
            >
              All insights
            </Link>
          </div>

          {analyses.length === 0 ? (
            <EmptyState
              icon={Bot}
              title="No analyses yet"
              description="Run an AI diagnosis on a failed pipeline to view root cause insights here."
            />
          ) : (
            <div className="space-y-3">
              {analyses.slice(0, 3).map((item) => (
                <motion.div
                  key={item.analysis_id || item.run_id}
                  whileHover={{ y: -1 }}
                  className="rounded-lg border border-[#E8E9ED] bg-[#F7F8FA]/60 p-3.5 transition"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-[#20232B]">
                      {item.analysis?.error_category}
                    </span>
                    <StatusBadge status={item.analysis?.severity} />
                  </div>
                  <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-[#858B98]">
                    {item.analysis?.root_cause}
                  </p>
                  <div className="mt-2.5 flex items-center justify-between text-[11px] text-[#858B98]">
                    <span className="font-mono">Run #{item.run_id}</span>
                    <span>
                      {Math.round((item.analysis?.confidence || 0) * 100)}% confidence
                    </span>
                  </div>
                </motion.div>
              ))}
            </div>
          )}
        </motion.section>
      </div>

      {/* Recent Pipeline Executions */}
      <motion.section
        variants={itemVariants}
        className="rounded-xl border border-[#E8E9ED] bg-white"
      >
        <div className="flex items-center justify-between border-b border-[#E8E9ED] px-6 py-4">
          <div>
            <h3 className="text-sm font-semibold text-[#20232B]">Recent Pipeline Executions</h3>
            <p className="text-xs text-[#858B98]">
              Latest GitHub Actions runs for{" "}
              <span className="font-medium text-[#20232B]">
                {selectedRepo?.full_name || "selected repository"}
              </span>
            </p>
          </div>
          <Link
            to="/pipelines"
            className="inline-flex items-center gap-1 text-xs font-medium text-[#6879D8] hover:underline"
          >
            View all
            <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {runs.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={GitBranch}
              title="No pipeline runs found"
              description="Trigger a GitHub Actions workflow in this repository to monitor executions."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-[#E8E9ED] text-xs font-medium text-[#858B98]">
                  <th className="px-6 py-3">Workflow</th>
                  <th className="px-4 py-3">Branch</th>
                  <th className="px-4 py-3">Commit</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Duration</th>
                  <th className="px-4 py-3">Triggered</th>
                  <th className="px-6 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E8E9ED]">
                {runs.slice(0, 6).map((run) => (
                  <tr key={run.run_id} className="transition hover:bg-[#F7F8FA]/70">
                    <td className="px-6 py-3.5">
                      <div className="font-medium text-[#20232B]">{run.workflow_name}</div>
                      <div className="text-xs text-[#858B98]">#{run.run_number || run.run_id}</div>
                    </td>
                    <td className="px-4 py-3.5">
                      <span className="inline-flex items-center gap-1 rounded-md bg-[#F7F8FA] px-2 py-0.5 font-mono text-xs text-[#20232B]">
                        <GitBranch className="h-3 w-3 text-[#858B98]" />
                        {run.branch || "—"}
                      </span>
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex items-center gap-1.5 font-mono text-xs text-[#858B98]">
                        <GitCommit className="h-3.5 w-3.5" />
                        {shortSha(run.commit_sha)}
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
                    <td className="px-6 py-3.5 text-right">
                      <Link
                        to={`/analysis?runId=${run.run_id}`}
                        className="inline-flex items-center gap-1 rounded-lg border border-[#E8E9ED] bg-white px-2.5 py-1 text-xs font-medium text-[#20232B] transition hover:border-[#6879D8] hover:text-[#6879D8]"
                      >
                        <Bot className="h-3.5 w-3.5" />
                        Analyze
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </motion.section>
    </motion.div>
  );
}
