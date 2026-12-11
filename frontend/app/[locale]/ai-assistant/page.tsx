"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import { useRouter } from "@/i18n/navigation";
import { useTranslations, useLocale } from "next-intl";
import {
  api,
  api_ai_models,
  getSecurityAlert,
  type AIModel,
  type TestModelResponse,
} from "@/lib/api";
import { loadAuthState } from "@/lib/auth";
import { Badge } from "@/components/ui/Badge";
import { useChatHistory, type ChatConversation } from "@/hooks/useChatHistory";
import { ChatHeader, ChatInput, ChatMessages, HeroPrompts, ChatHistoryPanel } from "./components";
import { useAIChat } from "./hooks/useAIChat";
import { getErrorMessage, convertToHistoryMessage, cleanModelName } from "./utils";
import { X, ShieldAlert } from "lucide-react";

/** 从告警详情页带入的调查上下文（真实后端数据，无推断补全） */
interface AlertContext {
  id: number;
  title: string;
  severity: string;
  agentName?: string | null;
  sourceIp?: string | null;
  status?: string | null;
}

export default function AIAssistantPage() {
  const router = useRouter();
  const locale = useLocale();
  const t = useTranslations("aiAssistant");
  const tCommon = useTranslations("common");
  const [mounted, setMounted] = useState(false);

  // Model state
  const [models, setModels] = useState<AIModel[]>([]);
  const [selectedModel, setSelectedModel] = useState<AIModel | null>(null);
  const [defaultModel, setDefaultModel] = useState<AIModel | null>(null);
  const [testingModel, setTestingModel] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<TestModelResponse | null>(null);
  const [showModelPanel, setShowModelPanel] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [copiedIndex, setCopiedIndex] = useState<number | null>(null);

  // UI state: history drawer is an overlay and starts closed so the workbench never shifts on load
  const [showHistoryPanel, setShowHistoryPanel] = useState(false);
  const skipAutoSaveRef = useRef(false);
  const [inputValue, setInputValue] = useState("");

  // Contextual AI：从 URL ?alert=<id> 读取调查上下文
  const [contextAlert, setContextAlert] = useState<AlertContext | null>(null);
  const [contextFailed, setContextFailed] = useState(false);
  const [contextDismissed, setContextDismissed] = useState(false);

  // Chat history hook
  const {
    conversations,
    filteredConversations,
    currentId,
    searchQuery,
    setSearchQuery,
    isLoaded: historyLoaded,
    createNewConversation,
    saveConversation,
    loadConversation,
    deleteConversation,
    renameConversation,
  } = useChatHistory();

  // AI Chat hook
  const {
    messages,
    loading,
    thinking,
    isStreaming,
    streamingMessage,
    sendMessage,
    loadConversation: loadChatConversation,
    clearChat,
  } = useAIChat({
    selectedModelId: selectedModel?.id,
    onConversationSave: saveConversation,
  });

  // Authentication & initialization
  useEffect(() => {
    setMounted(true);
    const authState = loadAuthState();
    if (!authState?.isAuthenticated) {
      router.push("/login");
      return;
    }
    void loadAIStatus();
    void loadModels();
  }, [router, locale]);

  // Auto-save conversation when messages change
  useEffect(() => {
    if (!historyLoaded || messages.length === 0) return;
    if (skipAutoSaveRef.current) {
      skipAutoSaveRef.current = false;
      return;
    }
    // Don't auto-save during typewriter streaming
    if (isStreaming || messages.some((m) => m.isStreaming)) return;

    const hasUserMessages = messages.some((m) => m.role === "user");
    if (hasUserMessages) {
      const validMessages = messages.filter(
        (m) => m && m.role && typeof m.content === "string" && m.content.trim() && !m.isStreaming
      );
      if (validMessages.length > 0) {
        const historyMessages = validMessages.map(convertToHistoryMessage) as any[];
        saveConversation(historyMessages, selectedModel?.id, selectedModel?.display_name);
      }
    }
  }, [messages, historyLoaded, isStreaming, selectedModel, saveConversation]);

  // Contextual AI：解析 ?alert=<id> 并加载真实告警数据（失败时诚实降级，不伪造上下文）
  useEffect(() => {
    const alertId = new URLSearchParams(window.location.search).get("alert");
    if (!alertId) return;
    let cancelled = false;
    getSecurityAlert(Number(alertId))
      .then((a) => {
        if (cancelled) return;
        setContextAlert({
          id: a.id,
          title: a.title,
          severity: a.severity,
          agentName: a.agent_name,
          sourceIp: a.source_ip,
          status: a.status,
        });
      })
      .catch(() => {
        if (!cancelled) setContextFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // 上下文随每次提问注入模型 payload（机器面向的英文事实行，不进聊天记录）
  const buildContextBlock = useCallback(() => {
    if (!contextAlert) return undefined;
    const facts = [
      `severity: ${contextAlert.severity}`,
      contextAlert.agentName ? `agent: ${contextAlert.agentName}` : null,
      contextAlert.sourceIp ? `source IP: ${contextAlert.sourceIp}` : null,
      contextAlert.status ? `status: ${contextAlert.status}` : null,
    ]
      .filter(Boolean)
      .join("; ");
    return `[Alert context] The user is investigating security alert #${contextAlert.id} "${contextAlert.title}" (${facts}). Ground your answer in this alert.`;
  }, [contextAlert]);

  const activeContext = contextDismissed ? null : contextAlert;

  const handleToggleHistory = useCallback(() => {
    setShowHistoryPanel((prev) => !prev);
  }, []);

  // Keyboard shortcuts
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "n") {
        e.preventDefault();
        handleNewChat();
      }
      if ((e.ctrlKey || e.metaKey) && e.key === "/") {
        e.preventDefault();
        handleToggleHistory();
      }
      if (e.key === "Escape" && showHistoryPanel) {
        setShowHistoryPanel(false);
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [showHistoryPanel, handleToggleHistory]);

  // Load conversation handler
  const handleLoadConversation = useCallback(
    (conv: ChatConversation) => {
      skipAutoSaveRef.current = true;
      loadConversation(conv.id);
      loadChatConversation(conv, models);

      if (conv.modelId) {
        const model = models.find((m) => m.id === conv.modelId);
        if (model) setSelectedModel(model);
      }
      setShowHistoryPanel(false);
    },
    [models, loadConversation, loadChatConversation]
  );

  // New chat handler
  const handleNewChat = useCallback(() => {
    clearChat();
    createNewConversation();
    setInputValue("");
    setShowHistoryPanel(false);
  }, [clearChat, createNewConversation]);

  const loadAIStatus = async () => {
    try {
      await api.get("/api/ai/status");
    } catch (error) {
      console.error("Failed to check AI status:", error);
    }
  };

  const loadModels = async () => {
    try {
      const response = await api_ai_models.listModels();
      setModels(response.models);
      const enabledModels = response.models.filter((m) => m.enabled);
      const resolvedDefaultModel = response.default_model_id
        ? (response.models.find((m) => m.id === response.default_model_id) ?? null)
        : null;

      setDefaultModel(resolvedDefaultModel);

      const savedModelId = localStorage.getItem("selectedModelId");
      const savedModel = savedModelId ? enabledModels.find((m) => m.id === savedModelId) : null;

      setSelectedModel((prevSelected) => {
        if (savedModel) return savedModel;
        if (resolvedDefaultModel?.enabled) return resolvedDefaultModel;
        if (prevSelected && enabledModels.some((m) => m.id === prevSelected.id))
          return prevSelected;
        return enabledModels[0] ?? null;
      });
      setTestResult(null);
    } catch (error) {
      console.error("Failed to load models:", error);
      setErrorMessage(getErrorMessage(error, t("errors.loadModelsFailed"), t));
    }
  };

  const testModelConnectivity = async (model: AIModel) => {
    setTestingModel(model.id);
    setTestResult(null);
    try {
      const result = await api_ai_models.testModel({ model_id: model.id });
      setTestResult(result);
    } catch (error) {
      setTestResult({
        success: false,
        model_id: model.id,
        error_message: getErrorMessage(error, t("errors.serviceFailed", { message: "" }), t),
      });
    } finally {
      setTestingModel(null);
    }
  };

  const setModelAsDefault = async (model: AIModel) => {
    try {
      await api_ai_models.setDefaultModel({ model_id: model.id });
      setDefaultModel(model);
    } catch (error) {
      setErrorMessage(getErrorMessage(error, t("errors.setDefaultFailed"), t));
    }
  };

  const handleModelSelect = (model: AIModel) => {
    setSelectedModel(model);
    localStorage.setItem("selectedModelId", model.id);
    setShowModelPanel(false);
  };

  const handleSubmit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const input = inputValue.trim();

    if (!input || loading || thinking || isStreaming) return;

    setInputValue("");
    await sendMessage(input, messages, buildContextBlock());
  };

  const handleSelectPrompt = async (prompt: string) => {
    setInputValue("");
    await sendMessage(prompt, messages, buildContextBlock());
  };

  const copyToClipboard = async (text: string, index: number) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedIndex(index);
      setTimeout(() => setCopiedIndex(null), 2000);
    } catch (error) {
      setErrorMessage(getErrorMessage(error, t("errors.copyFailed"), t));
    }
  };

  const formatTimeAgo = useCallback(
    (dateStr: string) => {
      const date = new Date(dateStr);
      const now = new Date();
      const diffMs = now.getTime() - date.getTime();
      const diffMins = Math.floor(diffMs / 60000);
      const diffHours = Math.floor(diffMs / 3600000);
      const diffDays = Math.floor(diffMs / 86400000);

      if (diffMins < 1) return t("history.justNow");
      if (diffMins < 60) return t("history.minutesAgo", { count: diffMins });
      if (diffHours < 24) return t("history.hoursAgo", { count: diffHours });
      return t("history.daysAgo", { count: diffDays });
    },
    [t]
  );

  if (!mounted) return null;

  const hasMessages = messages.length > 0;
  const currentConversation = conversations.find((c) => c.id === currentId);

  const activeModelName = selectedModel
    ? selectedModel.id === "auto"
      ? t("model.autoRoute")
      : cleanModelName(selectedModel.display_name, selectedModel.provider)
    : undefined;

  return (
    <div className="h-[calc(100vh-var(--header-h,3.5rem))] flex overflow-hidden bg-surface-ground relative">
      {/* Floating Error Toast */}
      {errorMessage && (
        <div className="absolute top-3 left-1/2 -translate-x-1/2 z-50 rounded-xl border border-severity-critical-border bg-severity-critical-bg backdrop-blur px-4 py-2 text-xs text-severity-critical-fg shadow-elevated flex items-center gap-3">
          <span>{errorMessage}</span>
          <button
            type="button"
            onClick={() => setErrorMessage(null)}
            className="p-1 hover:bg-surface-hover rounded cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Seamless Left Sub-Sidebar (History) */}
      <ChatHistoryPanel
        isOpen={showHistoryPanel}
        onToggle={handleToggleHistory}
        conversations={filteredConversations}
        currentId={currentId}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        onSelect={handleLoadConversation}
        onDelete={deleteConversation}
        onRename={renameConversation}
        onNewChat={handleNewChat}
        formatTimeAgo={formatTimeAgo}
      />

      {/* Main Workspace Column */}
      <div className="flex-1 flex flex-col min-w-0 h-full overflow-hidden relative">
        {/* Workspace Top Header */}
        <ChatHeader
          t={t}
          onClearChat={handleNewChat}
          onToggleHistory={handleToggleHistory}
          historyCount={conversations.length}
          loading={loading}
          thinking={thinking}
          isStreaming={isStreaming}
          currentTitle={currentConversation?.title}
          activeModelName={activeModelName}
        />

        {/* Contextual AI: active security alert context */}
        {(activeContext || contextFailed) && (
          <div className="flex-shrink-0 border-b border-border-subtle bg-surface-hover/50 px-4 py-2.5">
            {contextFailed ? (
              <p className="flex items-center gap-2 text-xs text-text-muted">
                <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                {t("context.loadFailed")}
              </p>
            ) : (
              activeContext && (
                <div className="flex items-center gap-2">
                  <ShieldAlert className="h-4 w-4 shrink-0 text-ai-fg" />
                  <Badge
                    severity={
                      (["critical", "high", "medium", "low", "info"].includes(
                        activeContext.severity
                      )
                        ? activeContext.severity
                        : "neutral") as "critical" | "high" | "medium" | "low" | "info" | "neutral"
                    }
                    size="xs"
                  >
                    #{activeContext.id}
                  </Badge>
                  <span className="min-w-0 flex-1 truncate text-xs font-medium text-text-primary">
                    {activeContext.title}
                  </span>
                  <button
                    type="button"
                    onClick={() => setContextDismissed(true)}
                    title={t("context.dismiss")}
                    aria-label={t("context.dismiss")}
                    className="shrink-0 rounded p-1 text-text-muted transition-colors hover:bg-surface-active hover:text-text-primary cursor-pointer"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              )
            )}
          </div>
        )}

        {/* Dynamic Content: Empty State Hero vs Active Chat Thread */}
        <div className="flex-1 min-h-0 overflow-hidden flex flex-col relative">
          {!hasMessages ? (
            <div className="flex-1 min-h-0 overflow-y-auto sidebar-scrollbar flex flex-col justify-center py-6">
              {activeContext && (
                <div className="mx-auto w-full max-w-3xl px-4 pb-4">
                  <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-text-tertiary">
                    {t("context.suggestions")}
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {[
                      t("context.promptAnalyze", {
                        id: activeContext.id,
                        title: activeContext.title,
                      }),
                      t("context.promptActions", { id: activeContext.id }),
                      t("context.promptInvestigate", { id: activeContext.id }),
                    ].map((prompt) => (
                      <button
                        type="button"
                        key={prompt}
                        onClick={() => handleSelectPrompt(prompt)}
                        disabled={loading || thinking || isStreaming}
                        className="rounded-lg border border-border-subtle bg-surface-card px-3 py-1.5 text-xs text-text-secondary transition-colors hover:border-border-strong hover:text-text-primary disabled:opacity-50 cursor-pointer"
                      >
                        {prompt}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              <HeroPrompts
                onSelectPrompt={handleSelectPrompt}
                disabled={loading || thinking || isStreaming}
                activeModelName={activeModelName}
              />
            </div>
          ) : (
            <ChatMessages
              messages={messages}
              streamingMessage={streamingMessage}
              thinking={thinking}
              copiedIndex={copiedIndex}
              onCopy={copyToClipboard}
              t={t}
            />
          )}
        </div>

        {/* Precision Ops Composer with Model Selector & Alert Context Picker */}
        <ChatInput
          input={inputValue}
          setInput={setInputValue}
          onSend={handleSubmit}
          loading={loading}
          thinking={thinking}
          isStreaming={isStreaming}
          t={t}
          tCommon={tCommon}
          selectedModel={selectedModel}
          models={models}
          defaultModel={defaultModel}
          testResult={testResult}
          testingModel={testingModel}
          showModelPanel={showModelPanel}
          setShowModelPanel={setShowModelPanel}
          onModelSelect={handleModelSelect}
          onTestModel={testModelConnectivity}
          onSetDefault={setModelAsDefault}
          onRefreshModels={loadModels}
          activeContext={activeContext}
          onAttachAlert={(alert) => {
            setContextAlert(alert);
            setContextDismissed(false);
            setContextFailed(false);
          }}
          onDismissContext={() => setContextDismissed(true)}
        />
      </div>
    </div>
  );
}
