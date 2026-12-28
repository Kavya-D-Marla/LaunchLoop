import { useMemo, useState } from "react";
import { motion } from "motion/react";
import { Activity } from "lucide-react";
import StatusBadge from "../components/StatusBadge";
import { DemoModeBanner, EmptyState } from "../components/StateFeedback";
import { MOCK_ACTIVITY_LOGS } from "../services/mockData";
import { formatRelativeTime } from "../utils/formatters";

const LEVELS = ["all", "info", "success", "warning", "error"];

export default function ActivityLogsPage() {
  const [level, setLevel] = useState("all");

  const filtered = useMemo(() => {
    if (level === "all") return MOCK_ACTIVITY_LOGS;
    return MOCK_ACTIVITY_LOGS.filter((entry) => entry.level === level);
  }, [level]);

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      <DemoModeBanner message="Activity feed is currently using temporary mock events until a dedicated backend /api/activity endpoint is implemented." />

      <div className="flex flex-col justify-between gap-4 rounded-xl border border-[#E8E9ED] bg-white p-5 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-lg font-semibold text-[#20232B]">Activity Logs</h2>
          <p className="mt-0.5 text-xs text-[#858B98]">
            Audit trail of pipeline executions, AI diagnoses, and human approval decisions.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {LEVELS.map((lvl) => (
            <button
              key={lvl}
              type="button"
              onClick={() => setLevel(lvl)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium capitalize transition ${
                level === lvl
                  ? "bg-[#191B22] text-white"
                  : "border border-[#E8E9ED] bg-[#F7F8FA] text-[#858B98] hover:text-[#20232B]"
              }`}
            >
              {lvl}
            </button>
          ))}
        </div>
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          icon={Activity}
          title="No activity logs"
          description="No audit events match the selected severity filter."
        />
      ) : (
        <div className="divide-y divide-[#E8E9ED] rounded-xl border border-[#E8E9ED] bg-white">
          {filtered.map((entry) => (
            <div key={entry.id} className="flex flex-col justify-between gap-2 p-4 sm:flex-row sm:items-center">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <StatusBadge
                    status={
                      entry.level === "error"
                        ? "failed"
                        : entry.level === "warning"
                        ? "pending"
                        : entry.level === "success"
                        ? "success"
                        : "in_progress"
                    }
                    label={entry.level}
                  />
                  <span className="text-xs font-semibold text-[#20232B]">{entry.actor}</span>
                </div>
                <p className="text-xs text-[#20232B]">{entry.message}</p>
              </div>
              <span className="shrink-0 text-xs text-[#858B98]">
                {formatRelativeTime(entry.timestamp)}
              </span>
            </div>
          ))}
        </div>
      )}
    </motion.div>
  );
}
