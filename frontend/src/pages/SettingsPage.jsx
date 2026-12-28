import { useState } from "react";
import { motion } from "motion/react";
import { CheckCircle2, Lock, Server, ShieldCheck } from "lucide-react";
import StatusBadge from "../components/StatusBadge";
import { useLaunchLoop } from "../hooks/useLaunchLoop";
import { API_BASE_URL } from "../services/apiClient";

export default function SettingsPage() {
  const { health, backendOnline, refreshContext } = useLaunchLoop();
  const [autoRefresh, setAutoRefresh] = useState(
    () => localStorage.getItem("launchloop_auto_refresh") !== "false"
  );
  const [savedNotice, setSavedNotice] = useState(false);

  const handleSavePrefs = (e) => {
    e.preventDefault();
    localStorage.setItem("launchloop_auto_refresh", String(autoRefresh));
    setSavedNotice(true);
    setTimeout(() => setSavedNotice(false), 2500);
  };

  const policy = health?.human_approval_policy || {
    autonomous_code_push: false,
    autonomous_command_execution: false,
    autonomous_pr_merge: false,
    autonomous_deployment: false,
    requires_explicit_human_approval: true,
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      {/* Backend Connection Status */}
      <section className="rounded-xl border border-[#E8E9ED] bg-white p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#6879D8]/10 text-[#6879D8]">
              <Server className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-[#20232B]">Backend Connection</h2>
              <p className="font-mono text-xs text-[#858B98]">{API_BASE_URL}</p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <StatusBadge
              status={backendOnline ? "success" : "failed"}
              label={backendOnline ? "Connected" : "Offline"}
            />
            <button
              type="button"
              onClick={refreshContext}
              className="rounded-lg border border-[#E8E9ED] bg-white px-3 py-1.5 text-xs font-medium text-[#20232B] hover:bg-[#F7F8FA]"
            >
              Test Connection
            </button>
          </div>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-4 border-t border-[#E8E9ED] pt-5 sm:grid-cols-3">
          <div className="rounded-lg bg-[#F7F8FA] p-3.5">
            <div className="text-xs text-[#858B98]">GitHub Integration</div>
            <div className="mt-1 flex items-center justify-between">
              <span className="text-sm font-medium text-[#20232B]">Backend Token</span>
              <StatusBadge
                status={health?.github_configured ? "success" : "cancelled"}
                label={health?.github_configured ? "Configured" : "Not Set"}
              />
            </div>
          </div>

          <div className="rounded-lg bg-[#F7F8FA] p-3.5">
            <div className="text-xs text-[#858B98]">AI Provider</div>
            <div className="mt-1 flex items-center justify-between">
              <span className="text-sm font-medium capitalize text-[#20232B]">
                {health?.llm_provider || "gemini"}
              </span>
              <StatusBadge
                status={health?.llm_configured ? "success" : "cancelled"}
                label={health?.llm_configured ? "Configured" : "Fallback Mode"}
              />
            </div>
          </div>

          <div className="rounded-lg bg-[#F7F8FA] p-3.5">
            <div className="text-xs text-[#858B98]">Environment</div>
            <div className="mt-1 text-sm font-medium capitalize text-[#20232B]">
              {health?.environment || "unknown"} {health?.version ? `· v${health.version}` : ""}
            </div>
          </div>
        </div>
      </section>

      {/* Human-in-the-Loop Safety Policy */}
      <section className="rounded-xl border border-[#E8E9ED] bg-white p-6">
        <div className="flex items-center gap-2.5">
          <ShieldCheck className="h-5 w-5 text-[#299B70]" />
          <h3 className="text-base font-semibold text-[#20232B]">
            Human-in-the-Loop Safety Policy
          </h3>
        </div>
        <p className="mt-1 text-xs text-[#858B98]">
          Enforced by the FastAPI backend. Secrets and API keys remain strictly on the server.
        </p>

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          {Object.entries(policy).map(([key, val]) => (
            <div
              key={key}
              className="flex items-center justify-between rounded-lg border border-[#E8E9ED] px-4 py-2.5 text-xs"
            >
              <span className="font-mono text-[#20232B]">{key}</span>
              <span
                className={`font-semibold ${val ? "text-[#299B70]" : "text-[#858B98]"}`}
              >
                {String(val)}
              </span>
            </div>
          ))}
        </div>
      </section>

      {/* Local UI Preferences */}
      <form
        onSubmit={handleSavePrefs}
        className="rounded-xl border border-[#E8E9ED] bg-white p-6"
      >
        <div className="flex items-center gap-2">
          <Lock className="h-4 w-4 text-[#6879D8]" />
          <h3 className="text-base font-semibold text-[#20232B]">UI Preferences (Local)</h3>
        </div>
        <p className="mt-1 text-xs text-[#858B98]">
          Stored in your browser. Configure `GITHUB_TOKEN` and `GEMINI_API_KEY` inside{" "}
          <code className="font-mono text-[#20232B]">backend/.env</code>.
        </p>

        <label className="mt-4 flex items-center gap-3 text-sm text-[#20232B]">
          <input
            type="checkbox"
            checked={autoRefresh}
            onChange={(e) => setAutoRefresh(e.target.checked)}
            className="h-4 w-4 rounded border-[#E8E9ED] accent-[#6879D8]"
          />
          <span>Automatically sync repository health on page load</span>
        </label>

        <div className="mt-5 flex items-center gap-3">
          <button
            type="submit"
            className="rounded-lg bg-[#6879D8] px-4 py-2 text-xs font-medium text-white transition hover:bg-[#5869C7]"
          >
            Save Preferences
          </button>
          {savedNotice && (
            <span className="inline-flex items-center gap-1 text-xs font-medium text-[#299B70]">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Saved locally
            </span>
          )}
        </div>
      </form>
    </motion.div>
  );
}
