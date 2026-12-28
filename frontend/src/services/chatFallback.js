/**
 * Clearly separated development fallback for POST /api/ai/chat.
 * Used ONLY when the backend /api/ai/chat endpoint is not yet available (404)
 * or the backend server is offline in local development.
 *
 * Uses the active analysis, error logs, and repository metadata passed in context
 * so follow-up questions remain grounded and never execute code or deploy changes.
 */

export function buildDevChatFallbackReply(message, context) {
  const q = (message || "").toLowerCase();
  const repo = context?.repository || "the selected repository";
  const workflow = context?.workflow_name || "CI workflow";
  const runId = context?.pipeline_id || "—";
  const analysis = context?.analysis || {};
  const category = analysis.error_category || "Pipeline Error";
  const rootCause =
    analysis.root_cause || "No root cause summary is attached to the current run yet.";
  const component = analysis.affected_component || "unknown component";
  const explanation =
    analysis.explanation ||
    "Inspect the extracted log lines for the failing step to confirm the exact stack trace.";
  const fixes = analysis.suggested_fixes || [];
  const tips = analysis.prevention_tips || [];
  const logExcerpt = context?.logs?.relevant_excerpt;

  if (q.includes("why") || q.includes("fail")) {
    const logHint = logExcerpt
      ? `\n\nKey log signal:\n${logExcerpt.split("\n").slice(0, 4).join("\n")}`
      : "";
    return (
      `For ${repo} (${workflow}, Run #${runId}), the failure is classified as **${category}** affecting \`${component}\`.\n\n` +
      `Probable root cause: ${rootCause}${logHint}`
    );
  }

  if (q.includes("simple") || q.includes("explain")) {
    return (
      `In simple terms: your \`${workflow}\` pipeline stopped because of a **${category}** in \`${component}\`.\n\n` +
      `${explanation}`
    );
  }

  if (q.includes("fix") || q.includes("solve") || q.includes("resolve")) {
    if (fixes.length === 0) {
      return `No automated fix steps were generated yet for Run #${runId}. Review the failing step in \`${component}\` and test the fix locally before pushing.`;
    }
    const primary = fixes[0];
    const stepsText = (primary.steps || []).map((s, i) => `${i + 1}. ${s}`).join("\n");
    return (
      `Recommended fix (${primary.risk_level || "medium"} risk — requires your approval):\n` +
      `**${primary.title}**\n${primary.description}\n\n` +
      (stepsText ? `Steps:\n${stepsText}` : "")
    );
  }

  if (q.includes("prevent") || q.includes("future") || q.includes("avoid")) {
    if (tips.length > 0) {
      return (
        `To prevent this **${category}** in future runs of ${repo}:\n` +
        tips.map((t) => `- ${t}`).join("\n")
      );
    }
    return `To prevent recurring failures in \`${component}\`, run your test and dependency checks locally or in a pre-commit hook before pushing.`;
  }

  return (
    `Here is what I see for ${repo} (Run #${runId}, **${category}**):\n\n` +
    `• Root cause: ${rootCause}\n` +
    `• Affected component: \`${component}\`\n` +
    (fixes[0] ? `• Top suggested fix: ${fixes[0].title} (${fixes[0].risk_level} risk)\n` : "") +
    `\nAsk about the logs, a simple explanation, fix steps, or prevention tips.`
  );
}
