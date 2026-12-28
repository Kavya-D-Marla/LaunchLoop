const STYLES = {
  success: "bg-[#299B70]/10 text-[#299B70] border-[#299B70]/25",
  failed: "bg-[#D65C5C]/10 text-[#D65C5C] border-[#D65C5C]/25",
  failure: "bg-[#D65C5C]/10 text-[#D65C5C] border-[#D65C5C]/25",
  in_progress: "bg-[#6879D8]/10 text-[#6879D8] border-[#6879D8]/25",
  running: "bg-[#6879D8]/10 text-[#6879D8] border-[#6879D8]/25",
  pending: "bg-[#6879D8]/10 text-[#6879D8] border-[#6879D8]/25",
  cancelled: "bg-[#858B98]/12 text-[#858B98] border-[#858B98]/25",
  rejected: "bg-[#D65C5C]/10 text-[#D65C5C] border-[#D65C5C]/25",
  approved: "bg-[#299B70]/10 text-[#299B70] border-[#299B70]/25",
  high: "bg-[#D65C5C]/10 text-[#D65C5C] border-[#D65C5C]/25",
  critical: "bg-[#D65C5C]/15 text-[#D65C5C] border-[#D65C5C]/30",
  medium: "bg-[#6879D8]/10 text-[#6879D8] border-[#6879D8]/25",
  low: "bg-[#299B70]/10 text-[#299B70] border-[#299B70]/25",
};

const LABELS = {
  in_progress: "Running",
  failed: "Failed",
  failure: "Failed",
  success: "Success",
  cancelled: "Cancelled",
  pending: "Pending",
  approved: "Approved",
  rejected: "Rejected",
};

export default function StatusBadge({ status, label }) {
  const key = (status || "cancelled").toLowerCase();
  const classes = STYLES[key] || STYLES.cancelled;
  const text = label || LABELS[key] || status || "Unknown";

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${classes}`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${
          key === "success" || key === "approved" || key === "low"
            ? "bg-[#299B70]"
            : key === "failed" || key === "failure" || key === "rejected" || key === "high" || key === "critical"
            ? "bg-[#D65C5C]"
            : key === "in_progress" || key === "running" || key === "pending" || key === "medium"
            ? "bg-[#6879D8]"
            : "bg-[#858B98]"
        }`}
      />
      {text}
    </span>
  );
}
