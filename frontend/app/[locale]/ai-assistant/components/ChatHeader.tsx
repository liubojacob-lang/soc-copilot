/** Chat header component with workspace session status, history drawer trigger, and new chat action */

"use client";

import { Brain, Plus, History, Sparkles } from "lucide-react";

interface ChatHeaderProps {
  t: (key: string) => string;
  onClearChat: () => void;
  onToggleHistory: () => void;
  historyCount?: number;
  loading: boolean;
  thinking: boolean;
  isStreaming: boolean;
  currentTitle?: string | null;
  activeModelName?: string | null;
}

export function ChatHeader({
  t,
  onClearChat,
  onToggleHistory,
  historyCount = 0,
  loading,
  thinking,
  isStreaming,
  currentTitle,
  activeModelName,
}: ChatHeaderProps) {
  const isBusy = loading || thinking || isStreaming;

  return (
    <div className="h-12 px-4 border-b border-border-subtle flex items-center justify-between bg-surface-card sticky top-0 z-20 flex-shrink-0">
      <div className="flex items-center gap-2.5 min-w-0">
        <button
          type="button"
          onClick={onToggleHistory}
          className="inline-flex items-center gap-1.5 px-2 py-1.5 rounded-lg border border-border-subtle bg-surface-ground hover:bg-surface-hover text-xs font-medium text-text-secondary hover:text-text-primary transition-colors cursor-pointer shrink-0"
          title={`${t("history.title")} (⌘/)`}
          aria-label={t("history.title")}
        >
          <History className="w-3.5 h-3.5" />
          <span className="hidden sm:inline">{t("history.title")}</span>
          {historyCount > 0 && (
            <span className="font-mono text-[10px] px-1 py-0.5 rounded bg-surface-card border border-border-subtle text-text-tertiary leading-none tabular-nums">
              {historyCount}
            </span>
          )}
        </button>

        <div className="h-4 w-px bg-border-subtle shrink-0" aria-hidden="true" />

        <div className="flex items-center gap-2 min-w-0">
          <div className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-ai-bg text-ai-fg border border-ai-border">
            <Brain className="w-3.5 h-3.5" />
          </div>
          <span className="text-xs sm:text-sm font-medium text-text-primary truncate max-w-[180px] sm:max-w-[320px]">
            {currentTitle || t("newSession")}
          </span>
          {activeModelName && (
            <span className="hidden md:inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium bg-surface-ground text-text-secondary border border-border-subtle shrink-0">
              <Sparkles className="w-2.5 h-2.5 text-ai-fg" />
              {activeModelName}
            </span>
          )}
        </div>
      </div>

      <div className="flex items-center gap-2 shrink-0">
        <button
          type="button"
          onClick={onClearChat}
          disabled={isBusy}
          className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-border-subtle bg-surface-card hover:bg-surface-hover text-xs font-medium text-text-primary hover:border-border-default transition-colors disabled:opacity-50 cursor-pointer"
          title={`${t("history.newChat")} (⌘N)`}
        >
          <Plus className="w-3.5 h-3.5 text-text-secondary" />
          <span className="hidden sm:inline">{t("history.newChat")}</span>
          <kbd className="hidden lg:inline text-[10px] px-1 py-0.5 bg-surface-ground text-text-tertiary rounded border border-border-subtle font-mono leading-none">
            ⌘N
          </kbd>
        </button>
      </div>
    </div>
  );
}
