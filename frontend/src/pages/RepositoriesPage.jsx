import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "motion/react";
import { ExternalLink, FolderGit2, GitBranch, Lock, Search, Unlock } from "lucide-react";
import { EmptyState, LoadingCard } from "../components/StateFeedback";
import { useLaunchLoop } from "../hooks/useLaunchLoop";
import { formatRelativeTime } from "../utils/formatters";

export default function RepositoriesPage() {
  const { repositories, selectedRepo, setSelectedRepo, loadingInit } = useLaunchLoop();
  const [query, setQuery] = useState("");
  const navigate = useNavigate();

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return repositories;
    return repositories.filter(
      (r) =>
        r.full_name.toLowerCase().includes(q) ||
        (r.description || "").toLowerCase().includes(q) ||
        (r.language || "").toLowerCase().includes(q)
    );
  }, [repositories, query]);

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="space-y-6"
    >
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 rounded-xl border border-[#E8E9ED] bg-white p-6 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-lg font-semibold text-[#20232B]">Connected Repositories</h2>
          <p className="mt-1 text-xs text-[#858B98]">
            Select a GitHub repository to monitor its CI/CD workflows and analyze failed runs.
          </p>
        </div>

        <div className="relative w-full sm:w-72">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#858B98]" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter repositories..."
            className="w-full rounded-lg border border-[#E8E9ED] bg-[#F7F8FA] py-2 pl-9 pr-3 text-xs text-[#20232B] outline-none transition focus:border-[#6879D8] focus:bg-white"
          />
        </div>
      </div>

      {loadingInit ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <LoadingCard key={i} lines={3} />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={FolderGit2}
          title="No matching repositories"
          description="Try clearing your search filter or verify your GitHub token scopes in the backend."
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {filtered.map((repo) => {
            const isSelected = selectedRepo?.full_name === repo.full_name;
            return (
              <motion.div
                key={repo.id}
                whileHover={{ y: -2 }}
                className={`flex flex-col justify-between rounded-xl border bg-white p-5 transition ${
                  isSelected
                    ? "border-[#6879D8] ring-1 ring-[#6879D8]/25"
                    : "border-[#E8E9ED] hover:border-[#D4D7DF]"
                }`}
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <FolderGit2 className="h-4 w-4 shrink-0 text-[#6879D8]" />
                      <h3 className="truncate text-sm font-semibold text-[#20232B]">
                        {repo.full_name}
                      </h3>
                    </div>
                    <span className="inline-flex items-center gap-1 rounded-full border border-[#E8E9ED] bg-[#F7F8FA] px-2 py-0.5 text-[11px] text-[#858B98]">
                      {repo.private ? (
                        <>
                          <Lock className="h-3 w-3" /> Private
                        </>
                      ) : (
                        <>
                          <Unlock className="h-3 w-3" /> Public
                        </>
                      )}
                    </span>
                  </div>

                  <p className="mt-2.5 line-clamp-2 text-xs leading-relaxed text-[#858B98]">
                    {repo.description || "No description provided."}
                  </p>
                </div>

                <div className="mt-5 space-y-3 border-t border-[#E8E9ED] pt-3.5">
                  <div className="flex items-center justify-between text-xs text-[#858B98]">
                    <span className="inline-flex items-center gap-1 font-mono">
                      <GitBranch className="h-3.5 w-3.5" />
                      {repo.default_branch}
                    </span>
                    <span>{repo.language || "—"}</span>
                    <span>{formatRelativeTime(repo.updated_at)}</span>
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedRepo(repo);
                        navigate("/pipelines");
                      }}
                      className={`flex-1 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                        isSelected
                          ? "bg-[#6879D8] text-white"
                          : "border border-[#E8E9ED] bg-[#F7F8FA] text-[#20232B] hover:border-[#6879D8] hover:text-[#6879D8]"
                      }`}
                    >
                      {isSelected ? "Active — View Pipelines" : "Select & Monitor"}
                    </button>
                    <a
                      href={repo.html_url}
                      target="_blank"
                      rel="noreferrer"
                      className="rounded-lg border border-[#E8E9ED] p-1.5 text-[#858B98] transition hover:bg-[#F7F8FA] hover:text-[#20232B]"
                      title="Open on GitHub"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  </div>
                </div>
              </motion.div>
            );
          })}
        </div>
      )}
    </motion.div>
  );
}
