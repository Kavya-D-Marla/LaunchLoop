import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { motion } from "motion/react";
import {
  Activity,
  Bot,
  FolderGit2,
  GitBranch,
  LayoutDashboard,
  Menu,
  RefreshCw,
  Settings,
  ShieldCheck,
  X,
} from "lucide-react";
import { useLaunchLoop } from "../hooks/useLaunchLoop";
import { DemoModeBanner } from "../components/StateFeedback";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/repositories", label: "Repositories", icon: FolderGit2 },
  { to: "/pipelines", label: "Pipelines", icon: GitBranch },
  { to: "/analysis", label: "AI Analysis", icon: Bot },
  { to: "/approvals", label: "Approvals", icon: ShieldCheck },
  { to: "/activity", label: "Activity Logs", icon: Activity },
  { to: "/settings", label: "Settings", icon: Settings },
];

export default function AppLayout() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  const {
    backendOnline,
    repositories,
    selectedRepo,
    setSelectedRepo,
    initNotice,
    refreshContext,
    loadingInit,
  } = useLaunchLoop();

  const currentNav =
    NAV_ITEMS.find((item) =>
      item.end ? location.pathname === item.to : location.pathname.startsWith(item.to)
    ) || NAV_ITEMS[0];

  const SidebarContent = () => (
    <div className="flex h-full flex-col bg-[#191B22] text-white">
      {/* Brand */}
      <div className="flex h-16 items-center justify-between border-b border-white/10 px-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#6879D8]/20 ring-1 ring-[#6879D8]/40">
            <span className="h-2.5 w-2.5 rounded-full bg-[#6879D8]" />
          </div>
          <div>
            <span className="text-sm font-semibold tracking-tight text-white">LaunchLoop</span>
            <p className="text-[11px] text-[#858B98]">CI/CD Intelligence</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          className="rounded-lg p-1 text-[#858B98] hover:bg-white/10 hover:text-white lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Navigation */}
      <nav className="flex-1 space-y-1 px-3 py-4">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `group relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-white/10 text-white"
                    : "text-[#858B98] hover:bg-white/5 hover:text-white"
                }`
              }
            >
              {({ isActive }) => (
                <>
                  {isActive && (
                    <motion.span
                      layoutId="sidebar-active-pill"
                      transition={{ type: "spring", stiffness: 380, damping: 32 }}
                      className="absolute left-0 top-1.5 bottom-1.5 w-1 rounded-r-full bg-[#6879D8]"
                    />
                  )}
                  <Icon
                    className={`h-4 w-4 transition-colors ${
                      isActive ? "text-[#6879D8]" : "text-[#858B98] group-hover:text-white"
                    }`}
                  />
                  <span>{item.label}</span>
                </>
              )}
            </NavLink>
          );
        })}
      </nav>

      {/* Monitoring Status Footer */}
      <div className="border-t border-white/10 p-4">
        <div className="rounded-xl bg-white/5 p-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-white/90">Pipeline Monitor</span>
            <span className="flex items-center gap-1.5 text-[11px] font-medium">
              <span className="relative flex h-2 w-2">
                <motion.span
                  animate={{ scale: [1, 1.9, 1], opacity: [0.75, 0, 0.75] }}
                  transition={{ duration: 2.2, repeat: Infinity, ease: "easeInOut" }}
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
              <span className={backendOnline ? "text-[#299B70]" : "text-[#858B98]"}>
                {backendOnline ? "Live" : "Demo"}
              </span>
            </span>
          </div>
          <p className="mt-1.5 text-[11px] leading-relaxed text-[#858B98]">
            Human-in-the-loop safety active. No autonomous pushes or deploys.
          </p>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#F7F8FA] text-[#20232B]">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block">
        <div className="sticky top-0 h-screen">
          <SidebarContent />
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/40"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <div className="relative z-10 w-64 max-w-[80vw]">
            <SidebarContent />
          </div>
        </div>
      )}

      {/* Main Workspace */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Bar */}
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-[#E8E9ED] bg-white/90 px-4 backdrop-blur sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-[#E8E9ED] p-2 text-[#20232B] hover:bg-[#F7F8FA] lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div>
              <h1 className="text-base font-semibold text-[#20232B]">{currentNav.label}</h1>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {/* Active Repository Selector */}
            {repositories.length > 0 && (
              <div className="hidden items-center gap-2 sm:flex">
                <span className="text-xs text-[#858B98]">Repository:</span>
                <select
                  value={selectedRepo?.full_name || ""}
                  onChange={(e) => {
                    const match = repositories.find((r) => r.full_name === e.target.value);
                    if (match) setSelectedRepo(match);
                  }}
                  className="rounded-lg border border-[#E8E9ED] bg-[#F7F8FA] px-3 py-1.5 text-xs font-medium text-[#20232B] outline-none transition focus:border-[#6879D8]"
                >
                  {repositories.map((repo) => (
                    <option key={repo.id} value={repo.full_name}>
                      {repo.full_name}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <button
              type="button"
              onClick={refreshContext}
              disabled={loadingInit}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E8E9ED] bg-white px-3 py-1.5 text-xs font-medium text-[#20232B] transition hover:bg-[#F7F8FA] disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loadingInit ? "animate-spin" : ""}`} />
              <span className="hidden sm:inline">Sync</span>
            </button>
          </div>
        </header>

        {/* Page Content */}
        <main className="mx-auto w-full max-w-7xl flex-1 space-y-6 p-4 sm:p-6 lg:p-8">
          {initNotice && <DemoModeBanner message={initNotice} onRetry={refreshContext} />}
          <Outlet />
        </main>
      </div>
    </div>
  );
}
