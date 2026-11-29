"use client";

import { useState, useEffect, useRef, useCallback, useMemo } from "react";
import { usePathname, Link } from "@/i18n/navigation";
import { useTranslations } from "next-intl";
import {
  X,
  Sparkles,
  Send,
  Trash2,
  ExternalLink,
  Copy,
  Check,
  Loader2,
  Compass,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/common/Button";
import { useFocusTrap } from "@/hooks/useFocusTrap";
import { ensureCSRFToken, addCSRFToken } from "@/lib/csrf";
import { getAuthHeaders } from "@/lib/api/auth";
import { OPEN_COPILOT_EVENT } from "@/components/GlobalSearch";

interface CopilotMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  model?: string;
}

export function CopilotDrawer() {
  const pathname = usePathname() ?? "/";
  const t = useTranslations("copilotDrawer");

  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState<CopilotMessage[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const drawerRef = useRef<HTMLDivElement>(null);
  const scrollEndRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  const close = useCallback(() => {
    abortRef.current?.abort();
    setIsOpen(false);
  }, []);

  useFocusTrap(isOpen, close, drawerRef);

  // Derive active route context automatically
  const routeContext = useMemo(() => {
    const alertMatch = pathname.match(/^\/alerts\/(\d+)/);
    if (alertMatch) {
      return {
        label: t("contextAlert", { id: alertMatch[1] }),
        prefix: `[Context: Security Alert #${alertMatch[1]} on ${pathname}]\n`,
      };
    }
    const caseMatch = pathname.match(/^\/cases\/([^/]+)/);
    if (caseMatch) {
      return {
        label: t("contextCase", { id: caseMatch[1].slice(0, 8) }),
        prefix: `[Context: Security Case ${caseMatch[1]} on ${pathname}]\n`,
      };
    }
    if (pathname.startsWith("/playbooks")) {
      return {
        label: t("contextPlaybooks"),
        prefix: `[Context: SOAR Playbooks on ${pathname}]\n`,
      };
    }
    return {
      label: t("contextGeneral"),
      prefix: "",
    };
  }, [pathname, t]);

  // Global shortcut Cmd+. / Ctrl+. and custom open event from Navigation / CommandPalette
  useEffect(() => {
    const onOpenEvent = () => setIsOpen(true);
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === ".") {
        e.preventDefault();
        setIsOpen((prev) => !prev);
      }
    };
    window.addEventListener(OPEN_COPILOT_EVENT, onOpenEvent);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener(OPEN_COPILOT_EVENT, onOpenEvent);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  useEffect(() => {
    scrollEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  const sendMessage = useCallback(
    async (rawText: string) => {
      const text = rawText.trim();
      if (!text || streaming) return;

      const userMsg: CopilotMessage = {
        id: `u-${Date.now()}`,
        role: "user",
        content: text,
      };
      const assistantId = `a-${Date.now() + 1}`;
      const historyPayload = messages.slice(-10).map((m) => ({
        role: m.role,
        content: m.content,
      }));

      setMessages((prev) => [
        ...prev,
        userMsg,
        { id: assistantId, role: "assistant", content: "" },
      ]);
      setInput("");
      setStreaming(true);

      const controller = new AbortController();
      abortRef.current = controller;

      try {
        await ensureCSRFToken();
        const requestInit = addCSRFToken({
          method: "POST",
          credentials: "include",
          signal: controller.signal,
          headers: {
            "Content-Type": "application/json",
            ...getAuthHeaders(),
          },
          body: JSON.stringify({
            message: `${routeContext.prefix}${text}`,
            conversation_history: historyPayload,
            model_id: "auto",
          }),
        });

        const res = await fetch("/api/v1/ai/chat/stream", requestInit);
        if (!res.ok || !res.body) {
          throw new Error(`HTTP ${res.status}`);
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let accumulated = "";
        let routedModel: string | undefined;

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const frames = buffer.split("\n\n");
          buffer = frames.pop() ?? "";

          for (const frame of frames) {
            const line = frame
              .split("\n")
              .map((l) => l.trim())
              .find((l) => l.startsWith("data:"));
            if (!line) continue;
            const jsonText = line.slice(5).trim();
            if (!jsonText) continue;
            try {
              const parsed = JSON.parse(jsonText);
              if (parsed.meta?.routed_model) {
                routedModel = parsed.meta.routed_model;
              }
              if (typeof parsed.delta === "string") {
                accumulated += parsed.delta;
                setMessages((prev) =>
                  prev.map((m) =>
                    m.id === assistantId ? { ...m, content: accumulated, model: routedModel } : m
                  )
                );
              }
            } catch {
              // Ignore partial non-JSON frame
            }
          }
        }

        if (!accumulated) {
          setMessages((prev) =>
            prev.map((m) => (m.id === assistantId ? { ...m, content: t("errorUnavailable") } : m))
          );
        }
      } catch (err) {
        if ((err as Error)?.name !== "AbortError") {
          setMessages((prev) =>
            prev.map((m) => (m.id === assistantId ? { ...m, content: t("errorUnavailable") } : m))
          );
        }
      } finally {
        setStreaming(false);
        abortRef.current = null;
      }
    },
    [messages, streaming, routeContext.prefix, t]
  );

  const handleCopy = async (id: string, content: string) => {
    try {
      await navigator.clipboard.writeText(content);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 1500);
    } catch {
      // Clipboard unavailable
    }
  };

  if (!isOpen) return null;

  const quickPrompts = [t("promptTriage"), t("promptContain"), t("promptSiem")];

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div
        className="fixed inset-0 bg-black/40 dark:bg-black/65 backdrop-blur-[2px]"
        onClick={close}
        aria-hidden="true"
      />

      <div
        ref={drawerRef}
        role="dialog"
        aria-modal="true"
        aria-label={t("title")}
        tabIndex={-1}
        className="relative z-10 flex h-full w-full max-w-md flex-col bg-surface-card border-l border-border-default shadow-lg"
      >
        {/* Header */}
        <div className="flex items-center justify-between gap-2 px-4 py-3 border-b border-border-subtle shrink-0">
          <div className="flex items-center gap-2 min-w-0">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-ai-bg border border-ai-border text-ai-fg shrink-0">
              <Sparkles className="h-3.5 w-3.5" />
            </span>
            <div className="min-w-0">
              <h2 className="text-sm font-semibold text-text-primary leading-tight truncate">
                {t("title")}
              </h2>
              <p className="text-[11px] text-text-tertiary truncate">{t("subtitle")}</p>
            </div>
          </div>

          <div className="flex items-center gap-1 shrink-0">
            <Link
              href="/ai-assistant"
              onClick={close}
              title={t("openFull")}
              className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium text-text-secondary hover:text-text-primary hover:bg-surface-hover border border-border-subtle transition-colors"
            >
              <span>{t("openFull")}</span>
              <ExternalLink className="w-3 h-3" />
            </Link>
            {messages.length > 0 && (
              <button
                type="button"
                onClick={() => setMessages([])}
                title={t("clear")}
                aria-label={t("clear")}
                className="p-1.5 rounded-md text-text-tertiary hover:text-text-primary hover:bg-surface-hover transition-colors"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            )}
            <button
              type="button"
              onClick={close}
              title={`${t("close")} (Esc)`}
              aria-label={t("close")}
              className="p-1.5 rounded-md text-text-tertiary hover:text-text-primary hover:bg-surface-hover transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Active Context Strip */}
        <div className="px-4 py-2 border-b border-border-subtle bg-surface-ground/60 flex items-center justify-between gap-2 text-[11px] shrink-0">
          <span className="inline-flex items-center gap-1.5 text-text-tertiary">
            <Compass className="w-3.5 h-3.5 text-ai-fg" />
            <span>{t("contextLabel")}:</span>
          </span>
          <span className="font-mono font-medium text-ai-fg px-2 py-0.5 rounded bg-ai-bg border border-ai-border truncate">
            {routeContext.label}
          </span>
        </div>

        {/* Messages Area */}
        <div className="flex-1 overflow-y-auto custom-scrollbar p-4 space-y-3">
          {messages.length === 0 ? (
            <div className="py-6 space-y-4">
              <div className="space-y-1">
                <p className="text-sm font-semibold text-text-primary">{t("emptyTitle")}</p>
                <p className="text-xs text-text-tertiary leading-relaxed">{t("emptyDesc")}</p>
              </div>
              <div className="space-y-2">
                {quickPrompts.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => void sendMessage(prompt)}
                    className="w-full text-left px-3 py-2.5 rounded-lg border border-border-subtle bg-surface-ground/60 hover:bg-surface-hover hover:border-border-default text-xs text-text-secondary hover:text-text-primary transition-colors"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={cn(
                  "rounded-lg px-3.5 py-2.5 text-xs leading-relaxed border",
                  msg.role === "user"
                    ? "ml-6 bg-surface-active border-border-default text-text-primary"
                    : "mr-2 bg-surface-ground border-border-subtle text-text-primary"
                )}
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-text-tertiary">
                    {msg.role === "user" ? "YOU" : msg.model || "COPILOT"}
                  </span>
                  {msg.role === "assistant" && msg.content && (
                    <button
                      type="button"
                      onClick={() => void handleCopy(msg.id, msg.content)}
                      className="inline-flex items-center gap-1 text-[10px] text-text-tertiary hover:text-text-primary transition-colors"
                    >
                      {copiedId === msg.id ? (
                        <>
                          <Check className="w-3 h-3 text-status-active" />
                          <span>{t("copied")}</span>
                        </>
                      ) : (
                        <>
                          <Copy className="w-3 h-3" />
                          <span>{t("copy")}</span>
                        </>
                      )}
                    </button>
                  )}
                </div>
                {msg.content ? (
                  <div className="whitespace-pre-wrap break-words">{msg.content}</div>
                ) : (
                  <span className="inline-flex items-center gap-1.5 text-text-tertiary">
                    <Loader2 className="w-3.5 h-3.5 animate-spin text-ai-fg" />
                    {t("streaming")}
                  </span>
                )}
              </div>
            ))
          )}
          <div ref={scrollEndRef} />
        </div>

        {/* Input Footer */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void sendMessage(input);
          }}
          className="border-t border-border-subtle p-3 bg-surface-ground/50 shrink-0"
        >
          <div className="flex items-center gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={streaming}
              placeholder={t("inputPlaceholder")}
              className="flex-1 h-9 px-3 rounded-lg bg-surface-input border border-border-default text-xs text-text-primary placeholder:text-text-tertiary focus:outline-none focus:border-accent-500 disabled:opacity-60"
            />
            <Button
              type="submit"
              size="sm"
              variant="primary"
              disabled={!input.trim() || streaming}
              isLoading={streaming}
              leftIcon={<Send className="w-3.5 h-3.5" />}
            >
              {t("send")}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
