import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { getApiErrorMessage } from "../services/apiClient";
import { fetchHealth, fetchRepositories } from "../services/launchloopApi";
import { MOCK_REPOSITORIES } from "../services/mockData";

const LaunchLoopContext = createContext(null);

export function LaunchLoopProvider({ children }) {
  const [health, setHealth] = useState(null);
  const [backendOnline, setBackendOnline] = useState(false);
  const [repositories, setRepositories] = useState([]);
  const [selectedRepo, setSelectedRepo] = useState(null);
  const [usingMockRepos, setUsingMockRepos] = useState(false);
  const [loadingInit, setLoadingInit] = useState(true);
  const [initNotice, setInitNotice] = useState("");

  const refreshContext = useCallback(async () => {
    setLoadingInit(true);
    setInitNotice("");
    try {
      const healthData = await fetchHealth();
      setHealth(healthData);
      setBackendOnline(true);

      if (healthData.github_configured) {
        const repoRes = await fetchRepositories({ page: 1, perPage: 30 });
        const items = repoRes.items || [];
        setRepositories(items);
        setUsingMockRepos(false);
        setSelectedRepo((prev) => {
          if (prev && items.some((r) => r.full_name === prev.full_name)) {
            return prev;
          }
          return items[0] || null;
        });
      } else {
        setRepositories(MOCK_REPOSITORIES);
        setUsingMockRepos(true);
        setSelectedRepo((prev) => prev || MOCK_REPOSITORIES[0]);
        setInitNotice(
          "Backend is online, but GITHUB_TOKEN is not configured yet. Showing temporary demo repositories."
        );
      }
    } catch (err) {
      setBackendOnline(false);
      setHealth(null);
      setRepositories(MOCK_REPOSITORIES);
      setUsingMockRepos(true);
      setSelectedRepo((prev) => prev || MOCK_REPOSITORIES[0]);
      setInitNotice(
        `${getApiErrorMessage(err)} Showing temporary demo data until the backend is running.`
      );
    } finally {
      setLoadingInit(false);
    }
  }, []);

  useEffect(() => {
    refreshContext();
  }, [refreshContext]);

  return (
    <LaunchLoopContext.Provider
      value={{
        health,
        backendOnline,
        repositories,
        selectedRepo,
        setSelectedRepo,
        usingMockRepos,
        loadingInit,
        initNotice,
        refreshContext,
      }}
    >
      {children}
    </LaunchLoopContext.Provider>
  );
}

export function useLaunchLoop() {
  const ctx = useContext(LaunchLoopContext);
  if (!ctx) {
    throw new Error("useLaunchLoop must be used inside LaunchLoopProvider");
  }
  return ctx;
}
