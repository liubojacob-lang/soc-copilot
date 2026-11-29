/** Chat input component with unified focus shell, auto-resizing textarea, model selector, and real alert context picker */

"use client";

import { useRef, useEffect, useState, useCallback } from "react";
import {
  Loader,
  X,
  ArrowUp,
  ChevronUp,
  Check,
  Wifi,
  WifiOff,
  Settings,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { cleanModelName } from "../utils";
import {
  listSecurityAlerts,
  type AIModel,
  type SecurityAlertItem,
  type TestModelResponse,
} from "@/lib/api";
import { Badge } from "@/components/ui/Badge";

export interface SelectedAlertContext {
  id: number;
  title: string;
  severity: string;
  agentName?: string | null;
  sourceIp?: string | null;
  status?: string | null;
}

interface ChatInputProps {
  input: string;
  setInput: (value: string) => void;
  onSend: () => void;
  loading: boolean;
  thinking: boolean;
  isStreaming: boolean;
  t: (key: string, values?: Record<string, string | number>) => string;
  tCommon: (key: string) => string;
  selectedModel: AIModel | null;
  models: AIModel[];
  defaultModel: AIModel | null;
  testResult: TestModelResponse | null;
  testingModel: string | null;
  showModelPanel: boolean;
  setShowModelPanel: (show: boolean) => void;
  onModelSelect: (model: AIModel) => void;
  onTestModel: (model: AIModel) => void;
  onSetDefault: (model: AIModel) => void;
  onRefreshModels: () => void;
  activeContext?: SelectedAlertContext | null;
  onAttachAlert?: (alert: SelectedAlertContext) => void;
  onDismissContext?: () => void;
}

export function ChatInput({
  input,
  setInput,
  onSend,
  loading,
  thinking,
  isStreaming,
  t,
  tCommon,
  selectedModel,
  models,
  defaultModel,
  testResult,
  testingModel,
  showModelPanel,
  setShowModelPanel,
  onModelSelect,
  onTestModel,
  onSetDefault,
  onRefreshModels,
  activeContext,
  onAttachAlert,
  onDismissContext,
}: ChatInputProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const modelPanelRef = useRef<HTMLDivElement>(null);
  const alertPanelRef = useRef<HTMLDivElement>(null);

  const [showAlertPanel, setShowAlertPanel] = useState(false);
  const [recentAlerts, setRecentAlerts] = useState<SecurityAlertItem[]>([]);
  const [loadingAlerts, setLoadingAlerts] = useState(false);

  // Auto-resize textarea based on content
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 180)}px`;
    }
  }, [input]);

  // Focus textarea on mount
  useEffect(() => {
    textareaRef.current?.focus();
  }, []);

  // Close popovers when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      const target = event.target as Node;
      if (modelPanelRef.current && !modelPanelRef.current.contains(target)) {
        setShowModelPanel(false);
      }
      if (alertPanelRef.current && !alertPanelRef.current.contains(target)) {
        setShowAlertPanel(false);
      }
    };
    if (showModelPanel || showAlertPanel) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [showModelPanel, showAlertPanel, setShowModelPanel]);

  const fetchRecentAlerts = useCallback(async () => {
    setLoadingAlerts(true);
    try {
      const res = await listSecurityAlerts({ page: 1, page_size: 8 });
      setRecentAlerts(res.alerts ?? []);
    } catch {
      setRecentAlerts([]);
    } finally {
      setLoadingAlerts(false);
    }
  }, []);

  const handleToggleAlertPanel = () => {
    const next = !showAlertPanel;
    setShowAlertPanel(next);
    if (next) {
      setShowModelPanel(false);
      void fetchRecentAlerts();
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (!loading && !thinking && !isStreaming && input.trim()) {
        onSend();
      }
    }
  };

  const isBusy = loading || thinking || isStreaming;
  const canSend = !isBusy && Boolean(input.trim());

  const enabledModels = models.filter((m) => m.enabled);
  const autoModel = enabledModels.find((m) => m.id === "auto" || m.provider === "auto");
  const manualModels = enabledModels.filter((m) => m.id !== "auto" && m.provider !== "auto");

  const activeModelLabel = selectedModel
    ? selectedModel.id === "auto"
      ? t("model.autoRoute")
      : cleanModelName(selectedModel.display_name, selectedModel.provider)
    : t("model.select");

  return (
    <div className="w-full max-w-3xl mx-auto px-4 pb-4 pt-1 flex-shrink-0">
      {/* Unified Focus Shell Card (eliminates double focus rectangle) */}
      <div className="composer-shell relative bg-surface-card border border-border-default shadow-sm rounded-xl transition-all p-3 flex flex-col gap-2">
        {/* Text Input */}
        <textarea
          ref={textareaRef}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={t("inputPlaceholder")}
          className="composer-input w-full bg-transparent text-text-primary placeholder:text-text-muted text-sm resize-none min-h-[44px] max-h-[180px] leading-relaxed px-1"
          disabled={isBusy}
          rows={1}
        />

        {/* Action & Status Row */}
        <div className="flex items-center justify-between gap-2 pt-2 border-t border-border-subtle">
          {/* Left: Model Selector + Alert Context Picker + Hint */}
          <div className="flex items-center gap-1.5 min-w-0">
            {/* Model Selector */}
            <div className="relative" ref={modelPanelRef}>
              {showModelPanel && (
                <div className="absolute bottom-full mb-2 left-0 w-60 bg-surface-card rounded-xl shadow-elevated border border-border-default z-50 overflow-hidden animate-fadeIn p-1.5">
                  <div className="px-2 py-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-text-tertiary">
                    <span>{t("model.panelTitle")}</span>
                    <button
                      type="button"
                      onClick={onRefreshModels}
                      className="p-0.5 hover:text-text-primary rounded transition-colors cursor-pointer"
                      title={tCommon("refresh")}
                      aria-label={tCommon("refresh")}
                    >
                      <RefreshCw className="w-3 h-3" />
                    </button>
                  </div>

                  {autoModel &&
                    (() => {
                      const isAutoSelected =
                        selectedModel?.id === autoModel.id ||
                        (!selectedModel && autoModel.id === "auto");
                      return (
                        <button
                          type="button"
                          onClick={() => {
                            onModelSelect(autoModel);
                            setShowModelPanel(false);
                          }}
                          className={`w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg text-xs transition-colors cursor-pointer ${
                            isAutoSelected
                              ? "bg-ai-bg text-ai-fg font-medium"
                              : "hover:bg-surface-hover text-text-secondary hover:text-text-primary"
                          }`}
                        >
                          <div className="flex items-center gap-2 min-w-0 flex-1">
                            <span className="w-2 h-2 rounded-full bg-ai shrink-0" />
                            <span className="truncate">{t("model.autoRoute")}</span>
                          </div>
                          <div className="flex items-center gap-1.5 shrink-0 ml-2">
                            <span className="text-[10px] px-1.5 py-0.5 leading-none rounded font-medium bg-ai-bg text-ai-fg border border-ai-border">
                              {t("model.recommended")}
                            </span>
                            <div className="w-3.5 h-3.5 flex items-center justify-center shrink-0">
                              {isAutoSelected && <Check className="w-3.5 h-3.5 text-ai-fg" />}
                            </div>
                          </div>
                        </button>
                      );
                    })()}

                  {manualModels.length > 0 && (
                    <>
                      <div className="my-1 border-t border-border-subtle" />
                      <div className="space-y-0.5 max-h-48 overflow-y-auto sidebar-scrollbar">
                        {manualModels.map((model) => {
                          const isSelected = selectedModel?.id === model.id;
                          const label = cleanModelName(model.display_name, model.provider);

                          return (
                            <button
                              type="button"
                              key={model.id}
                              onClick={() => {
                                onModelSelect(model);
                                setShowModelPanel(false);
                              }}
                              className={`w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg text-xs transition-colors cursor-pointer ${
                                isSelected
                                  ? "bg-surface-active text-text-primary font-medium"
                                  : "hover:bg-surface-hover text-text-secondary hover:text-text-primary"
                              }`}
                            >
                              <div className="flex items-center gap-2 min-w-0 flex-1">
                                <span
                                  className={`w-2 h-2 rounded-full shrink-0 ${
                                    isSelected
                                      ? "bg-accent-600 dark:bg-accent-400"
                                      : "bg-status-active"
                                  }`}
                                />
                                <span className="truncate">{label}</span>
                              </div>
                              <div className="w-3.5 h-3.5 flex items-center justify-center shrink-0 ml-2">
                                {isSelected && (
                                  <Check className="w-3.5 h-3.5 text-accent-600 dark:text-accent-400" />
                                )}
                              </div>
                            </button>
                          );
                        })}
                      </div>
                    </>
                  )}

                  {/* Micro-toolbar: Latency Test & Set Default */}
                  <div className="pt-1.5 mt-1 border-t border-border-subtle flex items-center justify-between px-1.5 text-[11px]">
                    <button
                      type="button"
                      onClick={() => selectedModel && onTestModel(selectedModel)}
                      disabled={!selectedModel || testingModel !== null}
                      className="inline-flex items-center gap-1 text-text-tertiary hover:text-text-primary transition-colors disabled:opacity-50 cursor-pointer"
                      title={t("model.testSpeedTitle")}
                    >
                      {testingModel ? (
                        <Loader className="w-3 h-3 animate-spin text-accent-500" />
                      ) : testResult?.model_id === selectedModel?.id ? (
                        testResult?.success ? (
                          <>
                            <Wifi className="w-3 h-3 text-status-active-fg" />
                            <span className="text-status-active-fg font-mono font-medium">
                              {testResult.latency_ms?.toFixed(0)}ms
                            </span>
                          </>
                        ) : (
                          <>
                            <WifiOff className="w-3 h-3 text-status-failed-fg" />
                            <span className="text-status-failed-fg">{t("model.testError")}</span>
                          </>
                        )
                      ) : (
                        <>
                          <Wifi className="w-3 h-3" />
                          <span>{t("model.testSpeed")}</span>
                        </>
                      )}
                    </button>

                    <button
                      type="button"
                      onClick={() => selectedModel && onSetDefault(selectedModel)}
                      disabled={!selectedModel || selectedModel.id === defaultModel?.id}
                      className="inline-flex items-center gap-1 text-text-tertiary hover:text-accent-600 dark:hover:text-accent-400 transition-colors disabled:opacity-40 cursor-pointer"
                      title={t("model.setDefault")}
                    >
                      <Settings className="w-3 h-3" />
                      <span>
                        {selectedModel?.id === defaultModel?.id
                          ? t("model.isDefault")
                          : t("model.setDefault")}
                      </span>
                    </button>
                  </div>
                </div>
              )}

              <button
                type="button"
                onClick={() => {
                  setShowAlertPanel(false);
                  setShowModelPanel(!showModelPanel);
                }}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium transition-colors border cursor-pointer ${
                  selectedModel?.id === "auto"
                    ? "bg-ai-bg hover:opacity-90 text-ai-fg border-ai-border"
                    : "bg-surface-ground hover:bg-surface-hover text-text-primary border-border-subtle"
                }`}
                title={t("model.switchTitle")}
              >
                <span
                  className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                    selectedModel?.id === "auto" ? "bg-ai" : "bg-status-active"
                  }`}
                />
                <span className="max-w-[130px] truncate">{activeModelLabel}</span>
                <ChevronUp
                  className={`w-3.5 h-3.5 text-text-tertiary transition-transform duration-150 ${
                    showModelPanel ? "rotate-180" : ""
                  }`}
                />
              </button>
            </div>

            {/* Real Alert Context Picker */}
            {onAttachAlert && (
              <div className="relative" ref={alertPanelRef}>
                {showAlertPanel && (
                  <div className="absolute bottom-full mb-2 left-0 w-72 sm:w-80 bg-surface-card rounded-xl shadow-elevated border border-border-default z-50 overflow-hidden animate-fadeIn p-1.5">
                    <div className="px-2 py-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-text-tertiary border-b border-border-subtle mb-1">
                      <span>{t("context.pickerTitle")}</span>
                      <button
                        type="button"
                        onClick={() => void fetchRecentAlerts()}
                        className="p-0.5 hover:text-text-primary rounded transition-colors cursor-pointer"
                        title={tCommon("refresh")}
                        aria-label={tCommon("refresh")}
                      >
                        <RefreshCw className={`w-3 h-3 ${loadingAlerts ? "animate-spin" : ""}`} />
                      </button>
                    </div>

                    {loadingAlerts ? (
                      <div className="py-5 text-center text-xs text-text-muted flex items-center justify-center gap-1.5">
                        <Loader className="w-3.5 h-3.5 animate-spin" />
                        <span>{t("context.loadingAlerts")}</span>
                      </div>
                    ) : recentAlerts.length === 0 ? (
                      <div className="py-5 text-center text-xs text-text-muted">
                        {t("context.noAlerts")}
                      </div>
                    ) : (
                      <div className="space-y-0.5 max-h-56 overflow-y-auto sidebar-scrollbar">
                        {recentAlerts.map((alert) => {
                          const isAttached = activeContext?.id === alert.id;
                          const sev = ["critical", "high", "medium", "low", "info"].includes(
                            alert.severity
                          )
                            ? (alert.severity as "critical" | "high" | "medium" | "low" | "info")
                            : "neutral";
                          return (
                            <button
                              key={alert.id}
                              type="button"
                              onClick={() => {
                                onAttachAlert({
                                  id: alert.id,
                                  title: alert.title,
                                  severity: alert.severity,
                                  agentName: alert.agent_name,
                                  sourceIp: alert.source_ip,
                                  status: alert.status,
                                });
                                setShowAlertPanel(false);
                              }}
                              className={`w-full flex items-center gap-2 px-2 py-1.5 rounded-lg text-left text-xs transition-colors cursor-pointer ${
                                isAttached
                                  ? "bg-surface-active text-text-primary font-medium"
                                  : "hover:bg-surface-hover text-text-secondary hover:text-text-primary"
                              }`}
                            >
                              <Badge severity={sev} size="xs">
                                #{alert.id}
                              </Badge>
                              <span className="truncate flex-1 min-w-0">{alert.title}</span>
                              {isAttached && (
                                <Check className="w-3.5 h-3.5 shrink-0 text-accent-600 dark:text-accent-400" />
                              )}
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}

                {activeContext ? (
                  <div className="inline-flex items-center gap-1 pl-2 pr-1 py-1 rounded-lg text-xs font-medium bg-surface-ground text-text-primary border border-border-default">
                    <button
                      type="button"
                      onClick={handleToggleAlertPanel}
                      className="inline-flex items-center gap-1 hover:text-accent-600 dark:hover:text-accent-400 transition-colors cursor-pointer"
                      title={activeContext.title}
                    >
                      <ShieldAlert className="w-3.5 h-3.5 text-ai-fg shrink-0" />
                      <span className="font-mono">
                        {t("context.alertAttached", { id: activeContext.id })}
                      </span>
                    </button>
                    {onDismissContext && (
                      <button
                        type="button"
                        onClick={onDismissContext}
                        className="p-0.5 rounded hover:bg-surface-hover text-text-tertiary hover:text-text-primary transition-colors cursor-pointer"
                        title={t("context.dismiss")}
                        aria-label={t("context.dismiss")}
                      >
                        <X className="w-3 h-3" />
                      </button>
                    )}
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={handleToggleAlertPanel}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium bg-surface-ground hover:bg-surface-hover text-text-secondary hover:text-text-primary border border-border-subtle transition-colors cursor-pointer"
                    title={t("context.attachAlertTitle")}
                  >
                    <ShieldAlert className="w-3.5 h-3.5 text-text-tertiary" />
                    <span className="hidden sm:inline">{t("context.attachAlert")}</span>
                  </button>
                )}
              </div>
            )}

            <span className="hidden md:inline-block text-[11px] text-text-muted select-none pl-1">
              {t("composer.hint")}
            </span>
          </div>

          {/* Right: Clear & Crisp Submit Button */}
          <div className="flex items-center gap-1.5 shrink-0">
            {input && !isBusy && (
              <button
                type="button"
                className="p-1.5 text-text-muted hover:text-text-primary hover:bg-surface-hover rounded-lg transition-colors cursor-pointer"
                title={tCommon("clear")}
                aria-label={tCommon("clear")}
                onClick={() => setInput("")}
              >
                <X className="w-4 h-4" />
              </button>
            )}

            <button
              type="button"
              onClick={onSend}
              disabled={!canSend}
              className={`px-3.5 py-1.5 rounded-lg transition-colors flex items-center gap-1.5 text-xs font-medium ${
                canSend
                  ? "bg-accent-600 hover:bg-accent-700 text-white cursor-pointer"
                  : "bg-surface-hover text-text-disabled border border-border-subtle cursor-not-allowed"
              }`}
            >
              {isBusy ? (
                <>
                  <Loader className="w-3.5 h-3.5 animate-spin" />
                  <span>{t("composer.analyzing")}</span>
                </>
              ) : (
                <>
                  <ArrowUp className="w-3.5 h-3.5" />
                  <span>{t("send")}</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Safety & Compliance Disclaimer */}
      <p className="text-[11px] text-text-muted text-center mt-2 select-none">
        {t("composer.disclaimer")}
      </p>
    </div>
  );
}
