import axios from "axios";

function normalizeApiBaseUrl(rawUrl) {
  const cleaned = (rawUrl || "http://localhost:8000").trim().replace(/\/+$/, "");
  return cleaned.endsWith("/api") ? cleaned : `${cleaned}/api`;
}

const API_BASE_URL = normalizeApiBaseUrl(import.meta.env.VITE_API_BASE_URL);

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: {
    "Content-Type": "application/json",
  },
});

// Request interceptor: attach non-sensitive user session header for conversation ownership
apiClient.interceptors.request.use(
  (config) => {
    const userId =
      typeof window !== "undefined" ? window.localStorage.getItem("launchloop_user_id") : null;
    if (userId && userId.trim()) {
      config.headers["X-User-Id"] = userId.trim();
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptor: normalize backend errors without exposing sensitive internals
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (axios.isAxiosError(error) && error.response) {
      const { status } = error.response;
      if (status === 401) {
        error.friendlyMessage =
          "Authentication failed or GitHub token is missing/expired in backend configuration.";
      } else if (status === 403) {
        error.friendlyMessage =
          "You do not have permission to access this resource or conversation.";
      } else if (status === 422) {
        const detail = error.response.data?.detail;
        error.friendlyMessage =
          typeof detail === "string"
            ? detail
            : "Invalid request parameters. Please check your input.";
      }
    }
    return Promise.reject(error);
  }
);

/**
 * Extract a clean, human-readable error message from an Axios error.
 */
export function getApiErrorMessage(error, fallback = "Unable to reach LaunchLoop backend.") {
  if (axios.isAxiosError(error)) {
    if (error.friendlyMessage) {
      return error.friendlyMessage;
    }
    const detail = error.response?.data?.detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
    if (error.response?.status === 401) {
      return "GitHub authentication is missing or invalid in the backend configuration.";
    }
    if (error.response?.status === 403) {
      return "Access denied for this resource.";
    }
    if (error.response?.status === 404) {
      return "The requested resource was not found.";
    }
    if (error.response?.status === 429) {
      return "GitHub or LLM API rate limit reached. Please retry shortly.";
    }
    if (error.code === "ERR_NETWORK" || !error.response) {
      return `Cannot connect to backend at ${API_BASE_URL}. Ensure FastAPI is running.`;
    }
  }
  return error?.message || fallback;
}

export { API_BASE_URL };
