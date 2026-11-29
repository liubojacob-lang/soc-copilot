"use client";

import { useState, useRef } from "react";
import { Link } from "@/i18n/navigation";
import { useFormatter, useTranslations } from "next-intl";
import {
  X,
  ExternalLink,
  Sparkles,
  Server,
  Globe,
  Clock,
  Shield,
  CheckCircle,
  Play,
  Briefcase,
  ChevronUp,
  ChevronDown,
  Send,
  AlertTriangle,
  Crosshair,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Badge, type Severity } from "@/components/ui/Badge";
import { Button } from "@/components/common/Button";
import { useFocusTrap } from "@/hooks/useFocusTrap";
import { useAlertDetail } from "@/hooks/useAlerts";
import type { SecurityAlertItem } from "@/lib/api";

export interface AlertTriageDrawerProps {
  /** Base alert item from list queue (renders immediately before detail hydration) */
  alert: SecurityAlertItem | null;
  /** Optional index/total in current page queue for J/K navigation controls */
  currentIndex?: number;
  queueLength?: number;
  onClose: () => void;
  onPrev?: () => void;
  onNext?: () => void;
  onStatusChange: (alertId: number, status: string) => Promise<void> | void;
  onEscalateToCase: (alert: SecurityAlertItem) => Promise<void> | void;
  onAddNote: (alertId: number, content: string) => Promise<void> | void;
  isUpdatingStatus?: boolean;
  isEscalating?: boolean;
  isAddingNote?: boolean;
}

const SEVERITY_BAR: Record<string, string> = {
  critical: "bg-severity-critical",
  high: "bg-severity-high",
  medium: "bg-severity-medium",
  low: "bg-severity-low",
  info: "bg-severity-info",
};

function mapSeverity(s: string): Severity {
  if (s === "critical" || s === "high" || s === "medium" || s === "low" || s === "info") {
    return s;
  }
  return "neutral";
}

function mapStatusSeverity(s: string): Severity {
  const m: Record<string, Severity> = {
    new: "info",
    investigating: "medium",
    resolved: "success",
    false_positive: "neutral",
    escalated: "high",
  };
  return m[s] || "neutral";
}

function formatTs(ts: string | null | undefined, format: ReturnType<typeof useFormatter>): string {
  if (!ts) return "—";
  try {
    const d = new Date(ts);
    if (isNaN(d.getTime())) return "—";
    return format.dateTime(d, { dateStyle: "medium", timeStyle: "short" });
  } catch {
    return "—";
  }
}

export function AlertTriageDrawer({
  alert: listAlert,
  currentIndex = -1,
  queueLength = 0,
  onClose,
  onPrev,
  onNext,
  onStatusChange,
  onEscalateToCase,
  onAddNote,
  isUpdatingStatus = false,
  isEscalating = false,
  isAddingNote = false,
}: AlertTriageDrawerProps) {
  const t = useTranslations("alerts");
  const tCommon = useTranslations("common");
  const format = useFormatter();
  const [noteText, setNoteText] = useState("");
  const mobileDrawerRef = useRef<HTMLDivElement>(null);

  // Fetch enriched detail (IOCs, MITRE, notes) while keeping list row visible immediately
  const { data: detailAlert } = useAlertDetail(listAlert ? listAlert.id : null);
  const alert = detailAlert ?? listAlert;

  // Focus trap activates only when rendered as overlay drawer on smaller screens;
  // on xl+ desktop it's a non-modal docked split pane so keyboard J/K works freely.
  const isSmallScreen =
    typeof window !== "undefined" ? window.matchMedia("(max-width: 1279px)").matches : false;
  useFocusTrap(Boolean(alert && isSmallScreen), onClose, mobileDrawerRef);

  if (!alert) return null;

  const aiTriage = (alert.raw_data as Record<string, any> | null | undefined)?.pipeline?.ai_triage;
  const iocs = alert.iocs ?? [];
  const mitreList = alert.mitre_tactics ?? [];
  const sevBarClass = SEVERITY_BAR[alert.severity] || "bg-severity-neutral";

  const statusLabelMap: Record<string, string> = {
    new: t("statusNew"),
    investigating: t("statusInvestigating"),
    resolved: t("statusResolved"),
    false_positive: t("statusFalsePositive"),
    escalated: t("statusEscalated"),
  };

  const severityLabelMap: Record<string, string> = {
    critical: t("severityCritical"),
    high: t("severityHigh"),
    medium: t("severityMedium"),
    low: t("severityLow"),
    info: t("severityInfo"),
  };

  const handleNoteSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = noteText.trim();
    if (!trimmed || isAddingNote) return;
    await onAddNote(alert.id, trimmed);
    setNoteText("");
  };

  const panelBody = (
    <div className="flex h-full flex-col bg-surface-card border border-border-subtle rounded-xl overflow-hidden">
      {/* 2px top severity accent bar */}
      <div className={cn("h-0.5 w-full shrink-0", sevBarClass)} aria-hidden="true" />

      {/* Top Inspector Header */}
      <div className="flex items-center justify-between gap-2 px-4 py-2.5 border-b border-border-subtle shrink-0 bg-surface-ground/50">
        <div className="flex items-center gap-2 min-w-0">
          <span className="font-mono text-xs font-semibold text-text-secondary tabular-nums">
            #{alert.id}
          </span>
          <Badge severity={mapSeverity(alert.severity)} size="xs" dot>
            {severityLabelMap[alert.severity] || alert.severity}
          </Badge>
          <Badge severity={mapStatusSeverity(alert.status)} size="xs">
            {statusLabelMap[alert.status] || alert.status}
          </Badge>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          {queueLength > 1 && (
            <div className="flex items-center mr-1 border border-border-subtle rounded-md overflow-hidden bg-surface-card">
              <button
                type="button"
                onClick={onPrev}
                disabled={currentIndex <= 0}
                title={`${t("triage.prevAlert")} (K)`}
                aria-label={t("triage.prevAlert")}
                className="p-1 text-text-tertiary hover:text-text-primary hover:bg-surface-hover disabled:opacity-35 disabled:cursor-not-allowed transition-colors"
              >
                <ChevronUp className="w-3.5 h-3.5" />
              </button>
              <span className="px-1.5 font-mono text-[10px] text-text-tertiary tabular-nums border-x border-border-subtle">
                {currentIndex >= 0 ? `${currentIndex + 1}/${queueLength}` : `—/${queueLength}`}
              </span>
              <button
                type="button"
                onClick={onNext}
                disabled={currentIndex < 0 || currentIndex >= queueLength - 1}
                title={`${t("triage.nextAlert")} (J)`}
                aria-label={t("triage.nextAlert")}
                className="p-1 text-text-tertiary hover:text-text-primary hover:bg-surface-hover disabled:opacity-35 disabled:cursor-not-allowed transition-colors"
              >
                <ChevronDown className="w-3.5 h-3.5" />
              </button>
            </div>
          )}

          <Link
            href={`/alerts/${alert.id}`}
            title={t("triage.openFullDetail")}
            className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium text-accent-600 dark:text-accent-400 hover:bg-surface-hover border border-border-subtle transition-colors"
          >
            <span className="hidden sm:inline">{t("triage.openFullDetail")}</span>
            <ExternalLink className="w-3 h-3" />
          </Link>

          <button
            type="button"
            onClick={onClose}
            title={`${t("triage.closePanel")} (Esc)`}
            aria-label={t("triage.closePanel")}
            className="p-1.5 rounded-md text-text-tertiary hover:text-text-primary hover:bg-surface-hover transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Scrollable Inspector Body */}
      <div className="flex-1 overflow-y-auto custom-scrollbar p-4 space-y-4">
        {/* Title + Timestamp */}
        <div className="space-y-1.5">
          <h2 className="text-sm font-semibold text-text-primary leading-snug break-words">
            {alert.title}
          </h2>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-text-tertiary font-mono tabular-nums">
            <span className="inline-flex items-center gap-1">
              <Clock className="w-3 h-3" />
              {formatTs(alert.event_timestamp || alert.created_at, format)}
            </span>
            {alert.rule_id && (
              <span className="inline-flex items-center gap-1">
                <Shield className="w-3 h-3" />
                {alert.rule_id}
              </span>
            )}
          </div>
        </div>

        {/* AI Pre-Triage Block */}
        {aiTriage ? (
          <div className="rounded-lg border border-ai-border bg-ai-bg p-3 space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-ai-fg">
                <Sparkles className="w-3.5 h-3.5" />
                {t("triage.aiPreTriage")}
              </span>
              {typeof aiTriage.confidence === "number" && (
                <span className="font-mono text-[11px] font-medium text-ai-fg tabular-nums">
                  {Math.round(
                    aiTriage.confidence <= 1 ? aiTriage.confidence * 100 : aiTriage.confidence
                  )}
                  %
                </span>
              )}
            </div>
            {aiTriage.summary && (
              <p className="text-xs text-text-primary leading-relaxed">{aiTriage.summary}</p>
            )}
          </div>
        ) : (
          <div className="rounded-lg border border-border-subtle bg-surface-ground/60 px-3 py-2.5 flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs text-text-tertiary">
              <Sparkles className="w-3.5 h-3.5 text-ai-fg" />
              {t("triage.aiNotRun")}
            </span>
            <Link
              href={`/alerts/${alert.id}`}
              className="text-xs font-medium text-ai-fg hover:underline shrink-0"
            >
              {t("triage.runAiInDetail")}
            </Link>
          </div>
        )}

        {/* Telemetry Grid */}
        <div className="grid grid-cols-2 gap-2">
          <div className="rounded-lg border border-border-subtle bg-surface-ground/60 p-2.5 min-w-0">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-text-tertiary flex items-center gap-1">
              <Server className="w-3 h-3" />
              {t("triage.host")}
            </div>
            <div
              title={alert.agent_name || undefined}
              className="font-mono text-xs font-medium text-text-primary truncate mt-1"
            >
              {alert.agent_name || "—"}
            </div>
          </div>

          <div className="rounded-lg border border-border-subtle bg-surface-ground/60 p-2.5 min-w-0">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-text-tertiary flex items-center gap-1">
              <AlertTriangle className="w-3 h-3" />
              {t("triage.source")}
            </div>
            <div
              title={alert.source || undefined}
              className="font-mono text-xs font-medium text-text-primary truncate mt-1"
            >
              {alert.source || "—"}
            </div>
          </div>

          <div className="rounded-lg border border-border-subtle bg-surface-ground/60 p-2.5 min-w-0">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-text-tertiary flex items-center gap-1">
              <Globe className="w-3 h-3" />
              {t("triage.sourceIp")}
            </div>
            <div
              title={alert.source_ip || undefined}
              className="font-mono text-xs font-medium text-text-primary truncate mt-1 tabular-nums"
            >
              {alert.source_ip || "—"}
            </div>
          </div>

          <div className="rounded-lg border border-border-subtle bg-surface-ground/60 p-2.5 min-w-0">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-text-tertiary flex items-center gap-1">
              <Crosshair className="w-3 h-3" />
              {t("triage.destIp")}
            </div>
            <div
              title={alert.destination_ip || undefined}
              className="font-mono text-xs font-medium text-text-primary truncate mt-1 tabular-nums"
            >
              {alert.destination_ip || "—"}
            </div>
          </div>
        </div>

        {/* Description */}
        {alert.description && (
          <div className="space-y-1">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-text-tertiary">
              {t("detail.description")}
            </div>
            <p className="text-xs text-text-secondary leading-relaxed whitespace-pre-wrap break-words rounded-lg border border-border-subtle bg-surface-ground/40 p-2.5">
              {alert.description}
            </p>
          </div>
        )}

        {/* MITRE ATT&CK */}
        {(mitreList.length > 0 || alert.rule_mitre) && (
          <div className="space-y-1.5">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-text-tertiary">
              {t("detail.mitreTitle")}
            </div>
            <div className="flex flex-wrap gap-1.5">
              {mitreList.length > 0 ? (
                mitreList.map((m, i) => (
                  <span
                    key={`${m.tactic}-${i}`}
                    className="font-mono text-[11px] px-2 py-0.5 rounded-md border border-border-subtle bg-surface-hover text-text-secondary"
                  >
                    {m.tactic}
                    {m.techniques?.length ? ` · ${m.techniques.join(", ")}` : ""}
                  </span>
                ))
              ) : (
                <span className="font-mono text-[11px] px-2 py-0.5 rounded-md border border-border-subtle bg-surface-hover text-text-secondary">
                  {alert.rule_mitre}
                </span>
              )}
            </div>
          </div>
        )}

        {/* Extracted IOCs */}
        <div className="space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-text-tertiary">
              {t("triage.iocs")}
            </span>
            <span className="font-mono text-[10px] text-text-tertiary tabular-nums">
              {iocs.length}
            </span>
          </div>
          {iocs.length > 0 ? (
            <div className="flex flex-wrap gap-1.5">
              {iocs.slice(0, 12).map((ioc, idx) => {
                const dotColor =
                  ioc.reputation === "malicious"
                    ? "bg-severity-critical"
                    : ioc.reputation === "suspicious"
                      ? "bg-severity-medium"
                      : "bg-text-tertiary";
                return (
                  <span
                    key={`${ioc.type}-${ioc.value}-${idx}`}
                    title={`${ioc.type}: ${ioc.value}${ioc.reputation ? ` (${ioc.reputation})` : ""}`}
                    className="inline-flex items-center gap-1.5 max-w-full font-mono text-[11px] px-2 py-1 rounded-md border border-border-subtle bg-surface-ground text-text-secondary"
                  >
                    <span className={cn("w-1.5 h-1.5 rounded-full shrink-0", dotColor)} />
                    <span className="text-text-tertiary uppercase text-[10px] shrink-0">
                      {ioc.type}
                    </span>
                    <span className="truncate text-text-primary">{ioc.value}</span>
                  </span>
                );
              })}
            </div>
          ) : (
            <p className="text-xs text-text-tertiary">{t("triage.noIocs")}</p>
          )}
        </div>

        {/* Quick Note Input */}
        <form onSubmit={handleNoteSubmit} className="space-y-1.5 pt-1">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-text-tertiary">
            {t("triage.addNote")}
          </div>
          <div className="flex items-center gap-2">
            <input
              type="text"
              value={noteText}
              onChange={(e) => setNoteText(e.target.value)}
              placeholder={t("triage.quickNotePlaceholder")}
              className="flex-1 h-8 px-2.5 text-xs rounded-md bg-surface-input border border-border-default text-text-primary placeholder:text-text-tertiary focus:outline-none focus:border-accent-500"
            />
            <Button
              type="submit"
              size="xs"
              variant="secondary"
              disabled={!noteText.trim() || isAddingNote}
              isLoading={isAddingNote}
              leftIcon={<Send className="w-3 h-3" />}
            >
              {tCommon("submit")}
            </Button>
          </div>
        </form>
      </div>

      {/* Sticky Quick Actions Footer */}
      <div className="border-t border-border-subtle bg-surface-ground/50 p-3.5 space-y-2.5 shrink-0">
        <div className="flex flex-wrap items-center gap-2">
          {alert.status !== "investigating" && (
            <Button
              size="xs"
              variant="secondary"
              disabled={isUpdatingStatus}
              onClick={() => onStatusChange(alert.id, "investigating")}
              leftIcon={<Play className="w-3 h-3" />}
            >
              {t("batch.investigate")}
            </Button>
          )}
          {alert.status !== "resolved" && (
            <Button
              size="xs"
              variant="primary"
              disabled={isUpdatingStatus}
              onClick={() => onStatusChange(alert.id, "resolved")}
              leftIcon={<CheckCircle className="w-3 h-3" />}
            >
              {t("batch.resolve")}
            </Button>
          )}
          {alert.status !== "false_positive" && (
            <Button
              size="xs"
              variant="outline"
              disabled={isUpdatingStatus}
              onClick={() => onStatusChange(alert.id, "false_positive")}
            >
              {t("batch.falsePositive")}
            </Button>
          )}
          <Button
            size="xs"
            variant="outline"
            disabled={isEscalating}
            isLoading={isEscalating}
            onClick={() => onEscalateToCase(alert)}
            leftIcon={<Briefcase className="w-3 h-3" />}
            className="ml-auto"
          >
            {t("triage.escalateToCase")}
          </Button>
        </div>

        <div className="hidden xl:flex items-center justify-between text-[10px] font-mono text-text-tertiary pt-1 border-t border-border-subtle/60">
          <span>{t("triage.shortcutHint")}</span>
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop xl+ Docked Split-Pane Inspector */}
      <aside
        aria-label={t("triage.inspect")}
        className="hidden xl:block w-[440px] 2xl:w-[480px] shrink-0 sticky top-[calc(var(--header-h)+1rem)] h-[calc(100vh-var(--header-h)-2rem)]"
      >
        {panelBody}
      </aside>

      {/* Smaller viewports (< xl) Slide-Over Overlay Drawer */}
      <div className="xl:hidden fixed inset-0 z-50 flex justify-end">
        <div
          className="fixed inset-0 bg-black/50 dark:bg-black/70 backdrop-blur-[2px]"
          onClick={onClose}
          aria-hidden="true"
        />
        <div
          ref={mobileDrawerRef}
          role="dialog"
          aria-modal="true"
          aria-label={t("triage.inspect")}
          tabIndex={-1}
          className="relative z-10 w-full max-w-md h-full p-2 sm:p-3"
        >
          {panelBody}
        </div>
      </div>
    </>
  );
}
