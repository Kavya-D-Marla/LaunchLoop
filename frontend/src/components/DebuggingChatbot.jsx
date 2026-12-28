import { useEffect, useMemo, useRef, useState } from "react";
import axios from "axios";
import { AlertCircle, Bot, FileText, Send, ShieldCheck, Sparkles, User } from "lucide-react";
import { getApiErrorMessage } from "../services/apiClient";
import { buildDevChatFallbackReply } from "../services/chatFallback";
import {
  fetchChatConversations,
  fetchChatHistory,
  sendAiChatMessage,
} from "../services/launchloopApi";

const SUGGESTED_QUESTIONS = [
  "Why did my pipeline fail?",
  "Explain this error in simple terms.",
  "How can I fix this issue?",
  "How can I prevent this error in the future?",
];

function formatTime(isoOrDate) {
  const date = isoOrDate instanceof Date ? isoOrDate : new Date(isoOrDate);
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export default function DebuggingChatbot({
  activeAnalysis,
  logData,
  selectedRepo,
  backendOnline,
  usingMockRepos,
}) {
  const [messages, setMessages] = useState([]);
  const [conversationId, setConversationId] = useState(null);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [usingFallback, setUsingFallback] = useState(false);
  const messagesEndRef = useRef(null);

  const pipelineId = activeAnalysis?.run_id || null;

  const chatContext = useMemo(() => {
    if (!activeAnalysis) return null;
    return {
      pipeline_id: activeAnalysis.run_id,
      repository: activeAnalysis.repository_full_name || selectedRepo?.full_name || "",
      workflow_name: activeAnalysis.workflow_name,
      branch: activeAnalysis.branch,
      commit_sha: activeAnalysis.commit_sha,
      status: activeAnalysis.status,
      conclusion: activeAnalysis.conclusion,
      analysis: activeAnalysis.analysis,
      logs: logData
        ? {
            logs_available: logData.logs_available,
            detected_categories: logData.detected_categories || [],
            extracted_errors: (logData.extracted_errors || []).slice(0, 10),
            relevant_excerpt: logData.relevant_excerpt || "",
          }
        : null,
    };
  }, [activeAnalysis, logData, selectedRepo?.full_name]);

  // Initialize / load persisted conversation when the inspected pipeline run changes
  useEffect(() => {
    let cancelled = false;
    setErrorMsg("");
    setUsingFallback(false);
    setConversationId(null);

    if (!activeAnalysis) {
      setMessages([]);
      return;
    }

    const welcomeMsg = {
      id: `welcome-${activeAnalysis.run_id}`,
      role: "assistant",
      content: `I've loaded the context for ${
        activeAnalysis.repository_full_name || "this repository"
      } (Run #${activeAnalysis.run_id} — ${
        activeAnalysis.analysis?.error_category || "Pipeline Failure"
      }). Ask any follow-up question below; I'll only suggest fixes for your review.`,
      suggestions: [],
      timestamp: new Date().toISOString(),
    };

    if (!backendOnline || usingMockRepos) {
      setMessages([welcomeMsg]);
      return;
    }

    async function loadExistingConversation() {
      try {
        const listRes = await fetchChatConversations(activeAnalysis.run_id);
        const latest = listRes?.items?.[0];
        if (latest?.conversation_id && !cancelled) {
          const detail = await fetchChatHistory(latest.conversation_id);
          if (!cancelled && detail?.messages?.length > 0) {
            setConversationId(detail.conversation_id);
            setMessages(
              detail.messages.map((m) => ({
                id: `msg-${m.id}`,
                role: m.role,
                content: m.content,
                suggestions: m.suggestions || [],
                timestamp: m.created_at,
              }))
            );
            return;
          }
        }
      } catch {
        // If no persisted conversation exists yet or endpoint is unavailable, start fresh
      }
      if (!cancelled) {
        setMessages([welcomeMsg]);
      }
    }

    loadExistingConversation();
    return () => {
      cancelled = true;
    };
  }, [activeAnalysis?.run_id, activeAnalysis?.analysis_id, backendOnline, usingMockRepos]);

  // Auto-scroll to latest message
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  const sendMessage = async (textToSend) => {
    const trimmed = (textToSend ?? input).trim();
    if (!trimmed || isLoading || !activeAnalysis) return;

    const userMessage = {
      id: `user-${Date.now()}`,
      role: "user",
      content: trimmed,
      timestamp: new Date().toISOString(),
    };

    const nextMessages = [...messages, userMessage];
    setMessages(nextMessages);
    if (textToSend === undefined) {
      setInput("");
    }
    setErrorMsg("");
    setIsLoading(true);

    const historyPayload = nextMessages.slice(-8).map((m) => ({
      role: m.role,
      content: m.content,
    }));

    // If backend is offline or in demo mode, use clearly separated dev fallback
    if (!backendOnline || usingMockRepos) {
      setTimeout(() => {
        const fallbackReply = buildDevChatFallbackReply(trimmed, chatContext);
        setUsingFallback(true);
        setMessages((prev) => [
          ...prev,
          {
            id: `ai-${Date.now()}`,
            role: "assistant",
            content: fallbackReply,
            timestamp: new Date().toISOString(),
          },
        ]);
        setIsLoading(false);
      }, 320);
      return;
    }

    try {
      const response = await sendAiChatMessage({
        pipelineId,
        message: trimmed,
        conversationId,
        context: chatContext,
        history: historyPayload,
      });

      if (response?.conversation_id) {
        setConversationId(response.conversation_id);
      }

      const replyText =
        response?.reply ||
        response?.answer ||
        response?.message ||
        "No response received from AI assistant.";

      setUsingFallback(false);
      setMessages((prev) => [
        ...prev,
        {
          id: `ai-${Date.now()}`,
          role: "assistant",
          content: replyText,
          suggestions: Array.isArray(response?.suggestions) ? response.suggestions : [],
          timestamp: response?.created_at || new Date().toISOString(),
        },
      ]);
    } catch (err) {
      const status = axios.isAxiosError(err) ? err.response?.status : null;
      const isEndpointMissing = status === 404 || status === 405;
      const isNetworkDown = axios.isAxiosError(err) && !err.response;

      if (isEndpointMissing || isNetworkDown) {
        // Endpoint not yet implemented on backend: use clearly labelled dev fallback
        const fallbackReply = buildDevChatFallbackReply(trimmed, chatContext);
        setUsingFallback(true);
        setMessages((prev) => [
          ...prev,
          {
            id: `ai-${Date.now()}`,
            role: "assistant",
            content: fallbackReply,
            timestamp: new Date().toISOString(),
          },
        ]);
      } else {
        setErrorMsg(getApiErrorMessage(err, "Failed to get a response from AI Assistant."));
      }
    } finally {
      setIsLoading(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  return (
    <section className="flex flex-col overflow-hidden rounded-xl border border-[#E8E9ED] bg-white">
      {/* Chatbot Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E8E9ED] bg-[#191B22] px-5 py-3.5 text-white">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#6879D8]/25 text-[#6879D8] ring-1 ring-[#6879D8]/40">
            <Bot className="h-4 w-4" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-white">LaunchLoop AI Assistant</h3>
            <div className="flex items-center gap-1.5 text-[11px] text-[#858B98]">
              <span className="h-1.5 w-1.5 rounded-full bg-[#299B70]" />
              <span className="text-[#299B70]">Online</span>
              <span>·</span>
              <span>{usingFallback ? "Dev Fallback Mode" : "Ready"}</span>
            </div>
          </div>
        </div>

        {/* Attached Context Indicators */}
        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          {activeAnalysis ? (
            <>
              <span className="inline-flex items-center gap-1 rounded-full bg-white/10 px-2.5 py-0.5 text-white/90">
                <Sparkles className="h-3 w-3 text-[#6879D8]" />
                Run #{activeAnalysis.run_id}
              </span>
              <span className="inline-flex items-center gap-1 rounded-full bg-white/10 px-2.5 py-0.5 text-white/90">
                <FileText className="h-3 w-3 text-[#299B70]" />
                {logData?.logs_available ? "Logs Attached" : "Analysis Context"}
              </span>
            </>
          ) : (
            <span className="text-[#858B98]">Select an analysis to chat</span>
          )}
        </div>
      </div>

      {/* Messages Area */}
      <div className="flex h-80 flex-col gap-3.5 overflow-y-auto bg-[#F7F8FA]/60 p-4 sm:h-96 sm:p-5">
        {!activeAnalysis ? (
          <div className="m-auto max-w-sm text-center">
            <Bot className="mx-auto h-8 w-8 text-[#858B98]" />
            <p className="mt-2 text-sm font-medium text-[#20232B]">No pipeline selected</p>
            <p className="mt-1 text-xs text-[#858B98]">
              Select a diagnosis from the history list or analyze a failed workflow run to start
              debugging with the AI Assistant.
            </p>
          </div>
        ) : (
          <>
            {messages.map((msg) => {
              const isUser = msg.role === "user";
              return (
                <div
                  key={msg.id}
                  className={`flex items-end gap-2.5 ${isUser ? "justify-end" : "justify-start"}`}
                >
                  {!isUser && (
                    <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-[#E8E9ED] bg-white text-[#6879D8]">
                      <Bot className="h-3.5 w-3.5" />
                    </div>
                  )}

                  <div
                    className={`max-w-[82%] rounded-2xl px-4 py-2.5 text-xs leading-relaxed sm:max-w-[75%] sm:text-sm ${
                      isUser
                        ? "rounded-br-sm bg-[#6879D8] text-white"
                        : "rounded-bl-sm border border-[#E8E9ED] bg-white text-[#20232B]"
                    }`}
                  >
                    <p className="whitespace-pre-wrap">{msg.content}</p>
                    {!isUser && Array.isArray(msg.suggestions) && msg.suggestions.length > 0 && (
                      <ul className="mt-2 space-y-1 border-t border-[#E8E9ED] pt-2 text-xs text-[#20232B]">
                        {msg.suggestions.map((sug, sIdx) => (
                          <li key={sIdx} className="flex items-start gap-1.5">
                            <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-[#6879D8]" />
                            <span>{sug}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                    <div
                      className={`mt-1.5 text-[10px] ${
                        isUser ? "text-right text-white/75" : "text-[#858B98]"
                      }`}
                    >
                      {formatTime(msg.timestamp)}
                    </div>
                  </div>

                  {isUser && (
                    <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#191B22] text-white">
                      <User className="h-3.5 w-3.5" />
                    </div>
                  )}
                </div>
              );
            })}

            {/* Typing / Loading Indicator */}
            {isLoading && (
              <div className="flex items-end gap-2.5">
                <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-[#E8E9ED] bg-white text-[#6879D8]">
                  <Bot className="h-3.5 w-3.5" />
                </div>
                <div className="rounded-2xl rounded-bl-sm border border-[#E8E9ED] bg-white px-4 py-3">
                  <div className="flex items-center gap-1.5">
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#858B98] [animation-delay:-0.2s]" />
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#858B98] [animation-delay:-0.1s]" />
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#858B98]" />
                  </div>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </>
        )}
      </div>

      {/* Error Banner */}
      {errorMsg && (
        <div className="flex items-center gap-2 border-t border-[#D65C5C]/25 bg-[#D65C5C]/8 px-4 py-2 text-xs text-[#D65C5C]">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Suggested Questions */}
      {activeAnalysis && (
        <div className="flex flex-wrap items-center gap-2 border-t border-[#E8E9ED] bg-white px-4 py-2.5">
          {SUGGESTED_QUESTIONS.map((q) => (
            <button
              key={q}
              type="button"
              disabled={isLoading}
              onClick={() => sendMessage(q)}
              className="rounded-full border border-[#E8E9ED] bg-[#F7F8FA] px-3 py-1 text-xs font-medium text-[#20232B] transition hover:border-[#6879D8] hover:text-[#6879D8] disabled:opacity-50"
            >
              {q}
            </button>
          ))}
        </div>
      )}

      {/* Message Input */}
      <div className="border-t border-[#E8E9ED] bg-white p-3.5">
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={!activeAnalysis || isLoading}
            placeholder="Ask anything about your pipeline failure..."
            className="flex-1 rounded-lg border border-[#E8E9ED] bg-[#F7F8FA] px-3.5 py-2 text-xs text-[#20232B] outline-none transition placeholder:text-[#858B98] focus:border-[#6879D8] focus:bg-white disabled:opacity-60 sm:text-sm"
          />
          <button
            type="button"
            onClick={() => sendMessage()}
            disabled={!activeAnalysis || !input.trim() || isLoading}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#6879D8] px-4 py-2 text-xs font-medium text-white transition hover:bg-[#5869C7] disabled:cursor-not-allowed disabled:opacity-50 sm:text-sm"
          >
            <Send className="h-3.5 w-3.5" />
            <span>Send</span>
          </button>
        </div>
        <div className="mt-2 flex items-center gap-1.5 text-[11px] text-[#858B98]">
          <ShieldCheck className="h-3.5 w-3.5 text-[#299B70]" />
          <span>
            Explanations & fix recommendations only. No automated code execution or deployment.
          </span>
        </div>
      </div>
    </section>
  );
}
