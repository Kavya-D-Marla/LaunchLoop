import { AlertCircle, Database, Inbox, RefreshCw } from "lucide-react";

export function LoadingCard({ lines = 3 }) {
  return (
    <div className="rounded-xl border border-[#E8E9ED] bg-white p-5">
      <div className="animate-pulse space-y-3">
        <div className="h-4 w-1/3 rounded bg-[#E8E9ED]" />
        {Array.from({ length: lines }).map((_, idx) => (
          <div key={idx} className="h-3 w-full rounded bg-[#F0F1F5]" />
        ))}
      </div>
    </div>
  );
}

export function EmptyState({ icon: Icon = Inbox, title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#E8E9ED] bg-white px-6 py-12 text-center">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-[#F7F8FA] text-[#858B98]">
        <Icon className="h-5 w-5" />
      </div>
      <h3 className="text-sm font-semibold text-[#20232B]">{title}</h3>
      {description && <p className="mt-1 max-w-md text-xs text-[#858B98]">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorBanner({ message, onRetry }) {
  if (!message) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#D65C5C]/30 bg-[#D65C5C]/8 px-4 py-3 text-sm text-[#20232B]">
      <div className="flex items-center gap-2.5">
        <AlertCircle className="h-4 w-4 shrink-0 text-[#D65C5C]" />
        <span className="text-xs sm:text-sm">{message}</span>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#E8E9ED] bg-white px-3 py-1.5 text-xs font-medium text-[#20232B] transition hover:bg-[#F7F8FA]"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </button>
      )}
    </div>
  );
}

export function DemoModeBanner({ message, onRetry }) {
  if (!message) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#6879D8]/25 bg-[#6879D8]/8 px-4 py-2.5 text-xs text-[#20232B]">
      <div className="flex items-center gap-2">
        <Database className="h-4 w-4 shrink-0 text-[#6879D8]" />
        <span>
          <strong className="font-semibold">Temporary Demo Data:</strong> {message}
        </span>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#E8E9ED] bg-white px-2.5 py-1 text-xs font-medium text-[#20232B] transition hover:bg-[#F7F8FA]"
        >
          <RefreshCw className="h-3 w-3" />
          Reconnect
        </button>
      )}
    </div>
  );
}
