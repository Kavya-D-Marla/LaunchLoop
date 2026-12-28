import axios from "axios";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, "") || "http://localhost:8000/api";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: {
    "Content-Type": "application/json",
  },
});

/**
 * Extract a clean, human-readable error message from an Axios error.
 */
export function getApiErrorMessage(error, fallback = "Unable to reach LaunchLoop backend.") {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
    if (error.response?.status === 401) {
      return "GitHub authentication is missing or invalid in the backend configuration.";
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
