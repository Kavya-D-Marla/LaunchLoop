import { useState } from "react";
import { motion } from "motion/react";
import { Check, ShieldCheck, X } from "lucide-react";
import StatusBadge from "../components/StatusBadge";
import { DemoModeBanner, EmptyState } from "../components/StateFeedback";
import { MOCK_APPROVAL_QUEUE } from "../services/mockData";
import { formatRelativeTime } from "../utils/formatters";

export default function ApprovalsPage() {
  const [items, setItems] = useState(MOCK_APPROVAL_QUEUE);
  const [filter, setFilter] = useState("all");

  const handleDecision = (id, decision) => {
    setItems((prev) =>
      prev.map((item) => (item.id === id ? { ...item, status: decision } : item))
    );
  };

  const filtered =
    filter === "all" ? items : items.filter((item) => item.status === filter);

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      <DemoModeBanner message="Approval workflow actions are currently using temporary mock data until a dedicated backend /api/approvals endpoint is added." />

      <div className="flex flex-col justify-between gap-4 rounded-xl border border-[#E8E9ED] bg-white p-5 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-lg font-semibold text-[#20232B]">Human-in-the-Loop Approvals</h2>
          <p className="mt-0.5 text-xs text-[#858B98]">
            Review AI-recommended code, config, or deployment actions before execution.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {["all", "pending", "approved", "rejected"].map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setFilter(tab)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium capitalize transition ${
                filter === tab
                  ? "bg-[#191B22] text-white"
                  : "border border-[#E8E9ED] bg-[#F7F8FA] text-[#858B98] hover:text-[#20232B]"
              }`}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          icon={ShieldCheck}
          title="No approval items"
          description="All matching fix proposals have been reviewed."
        />
      ) : (
        <div className="space-y-4">
          {filtered.map((item) => (
            <motion.div
              key={item.id}
              whileHover={{ y: -1 }}
              className="flex flex-col justify-between gap-4 rounded-xl border border-[#E8E9ED] bg-white p-5 sm:flex-row sm:items-center"
            >
              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-semibold text-[#20232B]">{item.title}</span>
                  <StatusBadge status={item.risk_level} label={`${item.risk_level} risk`} />
                  <StatusBadge status={item.status} />
                </div>
                <p className="text-xs text-[#858B98]">{item.description}</p>
                <div className="flex flex-wrap items-center gap-3 pt-1 text-[11px] text-[#858B98]">
                  <span className="font-medium text-[#20232B]">{item.repository}</span>
                  <span className="font-mono">Run #{item.run_id}</span>
                  <span>Action: {item.requested_action}</span>
                  <span>{formatRelativeTime(item.created_at)}</span>
                </div>
              </div>

              {item.status === "pending" ? (
                <div className="flex shrink-0 items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleDecision(item.id, "rejected")}
                    className="inline-flex items-center gap-1 rounded-lg border border-[#E8E9ED] bg-white px-3 py-1.5 text-xs font-medium text-[#D65C5C] transition hover:bg-[#D65C5C]/10"
                  >
                    <X className="h-3.5 w-3.5" />
                    Reject
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDecision(item.id, "approved")}
                    className="inline-flex items-center gap-1 rounded-lg bg-[#299B70] px-3 py-1.5 text-xs font-medium text-white transition hover:bg-[#238660]"
                  >
                    <Check className="h-3.5 w-3.5" />
                    Approve
                  </button>
                </div>
              ) : (
                <span className="text-xs font-medium capitalize text-[#858B98]">
                  Decision recorded: {item.status}
                </span>
              )}
            </motion.div>
          ))}
        </div>
      )}
    </motion.div>
  );
}
