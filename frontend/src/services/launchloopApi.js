import { apiClient } from "./apiClient";

/**
 * Service layer strictly mapped to LaunchLoop FastAPI endpoints.
 * No API keys or GitHub tokens are stored or sent from the frontend.
 */

export async function fetchHealth() {
  const { data } = await apiClient.get("/health");
  return data;
}

export async function fetchRepositories({ page = 1, perPage = 30 } = {}) {
  const { data } = await apiClient.get("/github/repositories", {
    params: { page, per_page: perPage },
  });
  return data;
}

export async function fetchRepositoryDetail(owner, repo) {
  const { data } = await apiClient.get(`/github/repositories/${owner}/${repo}`);
  return data;
}

export async function fetchWorkflows(owner, repo, { page = 1, perPage = 30 } = {}) {
  const { data } = await apiClient.get(`/workflows/${owner}/${repo}`, {
    params: { page, per_page: perPage },
  });
  return data;
}

export async function fetchWorkflowRuns(
  owner,
  repo,
  { page = 1, perPage = 20, branch, status } = {}
) {
  const params = { page, per_page: perPage };
  if (branch) params.branch = branch;
  if (status) params.status = status;
  const { data } = await apiClient.get(`/workflows/${owner}/${repo}/runs`, { params });
  return data;
}

export async function fetchWorkflowRunDetail(owner, repo, runId) {
  const { data } = await apiClient.get(`/workflows/${owner}/${repo}/runs/${runId}`);
  return data;
}

export async function fetchWorkflowRunLogs(owner, repo, runId) {
  const { data } = await apiClient.get(`/workflows/${owner}/${repo}/runs/${runId}/logs`);
  return data;
}

export async function analyzeWorkflowRun(owner, repo, runId) {
  const { data } = await apiClient.post(`/analysis/${owner}/${repo}/${runId}`);
  return data;
}

export async function fetchAnalysisById(analysisId) {
  const { data } = await apiClient.get(`/analysis/${analysisId}`);
  return data;
}

export async function fetchAnalysisHistory(owner, repo, { page = 1, perPage = 20 } = {}) {
  const { data } = await apiClient.get(`/analysis/${owner}/${repo}/history`, {
    params: { page, per_page: perPage },
  });
  return data;
}

/**
 * Send a context-aware debugging question to the FastAPI AI chatbot endpoint.
 * Expected backend endpoint: POST /api/ai/chat
 */
export async function sendAiChatMessage({ pipelineId, message, context, history = [] }) {
  const { data } = await apiClient.post("/ai/chat", {
    pipeline_id: pipelineId,
    message,
    context,
    history,
  });
  return data;
}
