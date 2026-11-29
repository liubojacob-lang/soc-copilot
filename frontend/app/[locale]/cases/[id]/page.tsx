"use client";

/**
 * Security Case Detail Page
 *
 * Features:
 * - Case basic info (title, description, severity, status, assigned, SLA)
 * - Status action bar with transitions + reason
 * - Linked alerts (add/remove)
 * - Timeline (aggregated view)
 * - Comments section
 * - Activity log
 */

import { useState, useMemo, useCallback, useEffect } from "react";
import { useParams } from "next/navigation";
import { useRouter, Link } from "@/i18n/navigation";
import { useFormatter, useTranslations } from "next-intl";
import {
  ArrowLeft,
  Briefcase,
  Check,
  Clock,
  User,
  Tag,
  Shield,
  AlertTriangle,
  RefreshCw,
  MessageSquare,
  Link as LinkIcon,
  Unlink,
  Send,
  History,
  Timer,
  Trash2,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/Badge";
import { LoadingState } from "@/components/common/LoadingState";
import { EmptyState } from "@/components/EmptyState";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { Button } from "@/components/common/Button";
import { BackButton } from "@/components/common";
import { useToast } from "@/components/Toast";
import {
  useCaseDetail,
  useCaseAlerts,
  useCaseComments,
  useCaseTimeline,
  useTransitionCase,
  useUpdateCase,
  useDeleteCase,
  useLinkAlert,
  useUnlinkAlert,
  useAddCaseComment,
} from "@/hooks/useCases";
import {
  mapCaseSeverity,
  STATUS_TRANSITIONS,
  type CaseStatus,
  type SecurityCase,
  type CaseAlert,
  type CaseComment,
  type CaseTimelineEvent,
} from "@/lib/api/cases";

// ── Helpers ──────────────────────────────────────────────

function getStatusLabel(status: string, t: (key: string) => string): string {
  const map: Record<string, string> = {
    new: t("cases.statusNew"),
    investigating: t("cases.statusInvestigating"),
    contained: t("cases.statusContained"),
    remediated: t("cases.statusRemediated"),
    closed: t("cases.statusClosed"),
    false_positive: t("cases.statusFalsePositive"),
  };
  return map[status] || status;
}

const LIFECYCLE_STAGES: CaseStatus[] = [
  "new",
  "investigating",
  "contained",
  "remediated",
  "closed",
];

function getStatusColor(status: string): string {
  const m: Record<string, string> = {
    new: "bg-status-investigating-bg text-status-investigating-fg border border-status-investigating-border",
    investigating:
      "bg-status-pending-bg text-status-pending-fg border border-status-pending-border",
    contained: "bg-ai-bg text-ai-fg border border-ai-border",
    remediated:
      "bg-status-resolved-bg text-status-resolved-fg border border-status-resolved-border",
    closed: "bg-surface-hover text-text-secondary border border-border-subtle",
    false_positive:
      "bg-status-disabled-bg text-status-disabled-fg border border-status-disabled-border",
  };
  return m[status] || "bg-surface-hover text-text-secondary border border-border-subtle";
}

function getTimelineIcon(eventType: string) {
  const icons: Record<string, React.ReactNode> = {
    created: <Shield className="w-3.5 h-3.5 text-status-investigating-fg" />,
    status_changed: <RefreshCw className="w-3.5 h-3.5 text-status-pending-fg" />,
    assigned: <User className="w-3.5 h-3.5 text-ai-fg" />,
    sla_updated: <Timer className="w-3.5 h-3.5 text-severity-high-fg" />,
    alert_linked: <LinkIcon className="w-3.5 h-3.5 text-status-resolved-fg" />,
    alert_unlinked: <Unlink className="w-3.5 h-3.5 text-severity-critical-fg" />,
    comment_added: <MessageSquare className="w-3.5 h-3.5 text-ai-fg" />,
    updated: <Clock className="w-3.5 h-3.5 text-text-tertiary" />,
  };
  return icons[eventType] || <Clock className="w-3.5 h-3.5 text-text-muted" />;
}

function getSlaInfo(slaDeadline: string | null): {
  text: string;
  expired: boolean;
  urgent: boolean;
} {
  if (!slaDeadline) return { text: "—", expired: false, urgent: false };
  const now = Date.now();
  const deadline = new Date(slaDeadline).getTime();
  const diff = deadline - now;
  if (diff <= 0) return { text: "OVERDUE", expired: true, urgent: true };
  const hours = Math.floor(diff / (1000 * 60 * 60));
  const minutes = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
  if (hours > 24) {
    const days = Math.floor(hours / 24);
    return { text: `${days}d ${hours % 24}h`, expired: false, urgent: false };
  }
  return { text: `${hours}h ${minutes}m`, expired: false, urgent: hours < 4 };
}

function formatDate(dateStr: string, format: ReturnType<typeof useFormatter>): string {
  return format.dateTime(new Date(dateStr), { dateStyle: "medium", timeStyle: "medium" });
}

// ── Status Transition Modal ──────────────────────────────

function StatusModal({
  isOpen,
  onClose,
  currentStatus,
  initialStatus = "",
  onTransition,
  t,
}: {
  isOpen: boolean;
  onClose: () => void;
  currentStatus: string;
  initialStatus?: CaseStatus | "";
  onTransition: (status: CaseStatus, reason: string) => void;
  t: (key: string) => string;
}) {
  const [selectedStatus, setSelectedStatus] = useState<CaseStatus | "">(initialStatus);
  const [reason, setReason] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setSelectedStatus(initialStatus);
      setReason("");
    }
  }, [isOpen, initialStatus]);

  const availableTransitions = STATUS_TRANSITIONS[currentStatus] || [];

  const handleSubmit = async () => {
    if (!selectedStatus) return;
    setSubmitting(true);
    try {
      await onTransition(selectedStatus, reason.trim());
      onClose();
    } finally {
      setSubmitting(false);
    }
  };

  // Lock background scroll and listen for ESC key when open
  useEffect(() => {
    if (!isOpen) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);

    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs animate-fade-in"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="relative bg-white dark:bg-surface-card rounded-2xl shadow-xl border border-border-subtle dark:border-border-strong w-full max-w-md p-6 animate-fade-in-up"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <h3 className="text-lg font-bold text-text-primary dark:text-white mb-4">
          {t("cases.transitionStatus")}
        </h3>

        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-text-secondary dark:text-text-muted mb-2">
              {t("cases.newStatus")}
            </label>
            <div className="flex flex-wrap gap-2">
              {availableTransitions.map((status) => (
                <button
                  key={status}
                  onClick={() => setSelectedStatus(status as CaseStatus)}
                  className={cn(
                    "px-3 py-1.5 rounded-lg focus-visible:ring-2 focus-visible:ring-primary-600/50 text-sm font-medium border transition-colors",
                    selectedStatus === status
                      ? "border-blue-500 bg-blue-50 text-blue-700 dark:border-blue-400 dark:bg-blue-900/30 dark:text-blue-300"
                      : "border-border-subtle text-text-secondary dark:border-gray-600 dark:text-text-muted hover:border-border-subtle"
                  )}
                >
                  {getStatusLabel(status, t)}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-text-secondary dark:text-text-muted mb-1">
              {t("cases.reason")}
            </label>
            <textarea
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              rows={2}
              className="w-full px-3 py-2 rounded-lg border border-border-subtle dark:border-gray-600 bg-white dark:bg-surface-active text-sm"
              placeholder={t("cases.reasonPlaceholder")}
            />
          </div>
        </div>

        <div className="flex justify-end gap-2 mt-6">
          <button
            onClick={onClose}
            className="px-4 py-2 text-sm text-text-secondary dark:text-text-muted hover:bg-surface-hover active:bg-surface-hover dark:hover:bg-surface-active active:bg-surface-active rounded-lg"
          >
            Cancel
          </button>
          <button
            onClick={handleSubmit}
            disabled={!selectedStatus || submitting}
            className="px-4 py-2 text-sm bg-blue-600 text-white rounded-lg hover:bg-blue-700 active:bg-blue-700 disabled:opacity-50"
          >
            {submitting ? "..." : t("cases.confirmTransition")}
          </button>
        </div>
      </div>
    </div>
  );
}

// ── Link Alert Modal ──────────────────────────────────────

function LinkAlertModal({
  isOpen,
  onClose,
  onLink,
  t,
}: {
  isOpen: boolean;
  onClose: () => void;
  onLink: (alertId: number) => void;
  t: (key: string) => string;
}) {
  const [alertId, setAlertId] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const id = parseInt(alertId, 10);
    if (isNaN(id)) return;
    setSubmitting(true);
    try {
      await onLink(id);
      onClose();
    } finally {
      setSubmitting(false);
    }
  };

  // Lock background scroll and listen for ESC key when open
  useEffect(() => {
    if (!isOpen) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);

    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs animate-fade-in"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="relative bg-white dark:bg-surface-card rounded-2xl shadow-xl border border-border-subtle dark:border-border-strong w-full max-w-sm p-6 animate-fade-in-up"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <h3 className="text-lg font-bold text-text-primary dark:text-white mb-4">
          {t("cases.linkAlert")}
        </h3>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-text-secondary dark:text-text-muted mb-1">
              {t("cases.alertId")}
            </label>
            <input
              type="number"
              value={alertId}
              onChange={(e) => setAlertId(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-border-subtle dark:border-gray-600 bg-white dark:bg-surface-active text-sm"
              placeholder="e.g. 1234"
              required
            />
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-sm text-text-secondary dark:text-text-muted hover:bg-surface-hover active:bg-surface-hover dark:hover:bg-surface-active active:bg-surface-active rounded-lg"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting || !alertId}
              className="px-4 py-2 text-sm bg-blue-600 text-white rounded-lg hover:bg-blue-700 active:bg-blue-700 disabled:opacity-50"
            >
              {submitting ? "..." : t("cases.link")}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Main Component ─────────────────────────────────────

export default function CaseDetailPage() {
  const format = useFormatter();
  const params = useParams();
  const router = useRouter();
  const t = useTranslations();
  const { showToast: addToast } = useToast();
  const id = params?.id as string;

  // ── Data ───────────────────────────────────────────
  const { data: caseData, isLoading, error } = useCaseDetail(id);
  const { data: alerts } = useCaseAlerts(id);
  const { data: comments } = useCaseComments(id);
  const { data: timeline } = useCaseTimeline(id);

  // ── Mutations ──────────────────────────────────────
  const transitionCase = useTransitionCase();
  const linkAlert = useLinkAlert();
  const unlinkAlert = useUnlinkAlert();
  const addComment = useAddCaseComment();
  const deleteCase = useDeleteCase();
  const updateCase = useUpdateCase();

  // ── Modal state ────────────────────────────────────
  const [statusModalOpen, setStatusModalOpen] = useState(false);
  const [pendingStage, setPendingStage] = useState<CaseStatus | "">("");
  const [linkAlertModalOpen, setLinkAlertModalOpen] = useState(false);
  const [newComment, setNewComment] = useState("");
  const [submittingComment, setSubmittingComment] = useState(false);

  // ── Handlers ───────────────────────────────────────
  const handleTransition = useCallback(
    async (status: CaseStatus, reason: string) => {
      await transitionCase.mutateAsync({ id, payload: { status, reason } });
      addToast(`Status changed to ${getStatusLabel(status, t)}`, "success");
    },
    [id, transitionCase, addToast, t]
  );

  const handleLinkAlert = useCallback(
    async (alertId: number) => {
      await linkAlert.mutateAsync({ caseId: id, alertId });
      addToast("Alert linked", "success");
    },
    [id, linkAlert, addToast]
  );

  const handleUnlinkAlert = useCallback(
    async (alertId: number) => {
      await unlinkAlert.mutateAsync({ caseId: id, alertId });
      addToast("Alert unlinked", "success");
    },
    [id, unlinkAlert, addToast]
  );

  const handleAddComment = useCallback(async () => {
    if (!newComment.trim()) return;
    setSubmittingComment(true);
    try {
      await addComment.mutateAsync({ caseId: id, payload: { content: newComment.trim() } });
      setNewComment("");
      addToast("Comment added", "success");
    } catch {
      addToast("Failed to add comment", "error");
    } finally {
      setSubmittingComment(false);
    }
  }, [id, newComment, addComment, addToast]);

  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);

  const handleDelete = useCallback(() => {
    setShowDeleteConfirm(true);
  }, []);

  const confirmDelete = useCallback(async () => {
    try {
      await deleteCase.mutateAsync(id);
      addToast("Case deleted", "success");
      router.push("/cases");
    } catch {
      addToast("Failed to delete case", "error");
    } finally {
      setShowDeleteConfirm(false);
    }
  }, [id, deleteCase, addToast, router]);

  // ── Loading ────────────────────────────────────────
  if (isLoading) {
    return (
      <div className="min-h-screen bg-surface-ground">
        <div className="max-w-[1600px] mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <LoadingState isLoading={true} type="skeleton" skeletonType="card" />
        </div>
      </div>
    );
  }

  // ── Error ──────────────────────────────────────────
  if (error || !caseData) {
    return (
      <div className="min-h-screen bg-surface-ground">
        <div className="max-w-[1600px] mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <EmptyState
            icon="alert"
            title={t("cases.notFoundTitle")}
            description={t("cases.notFoundDescription")}
            action={
              <button
                onClick={() => router.push("/cases")}
                className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 active:bg-blue-700 text-sm"
              >
                ← Back to Cases
              </button>
            }
          />
        </div>
      </div>
    );
  }

  const c = caseData;
  const sla = getSlaInfo(c.sla_deadline);

  return (
    <div className="min-h-screen bg-surface-ground pb-12">
      {/* Header — Linear/Vercel style */}
      <div className="bg-surface-card border-b border-border-subtle shadow-subtle">
        <div className="max-w-[1600px] mx-auto px-4 sm:px-6 lg:px-8 pt-3 pb-4">
          {/* Ghost breadcrumb back link */}
          <BackButton
            fallbackUrl="/cases"
            label={t("common.back")}
            variant="ghost"
            className="mb-2 -ml-1"
          />

          {/* Title + badges */}
          <div className="flex items-center gap-2 flex-wrap">
            <div className="p-1.5 bg-accent-500/10 border border-accent-500/20 rounded-lg shrink-0">
              <Briefcase className="w-4 h-4 text-accent-600 dark:text-accent-400" />
            </div>
            <h1 className="text-xl font-bold tracking-tight text-text-primary leading-snug">
              {c.title}
            </h1>
            <Badge severity={mapCaseSeverity(c.severity) as any} variant="pill">
              {c.severity}
            </Badge>
            <span
              className={cn(
                "px-2.5 py-0.5 rounded-full text-xs font-medium",
                getStatusColor(c.status)
              )}
            >
              {getStatusLabel(c.status, t)}
            </span>
            {/* SLA 已超期 / 即将超期：走 severity 语义 token。
                tailwind.config.ts 明示"禁止在组件里再裸写 red/orange/amber"，
                且 severity 槽位在 globals.css 里已带明暗两套值 —— 不需要 dark: 变体。
                原先写 text-red-600 在深色下只有 3.7:1、text-amber-600 浅色下 3.19:1。 */}
            {sla.expired && (
              <span className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-severity-critical-bg text-severity-critical-fg border border-severity-critical-border flex items-center gap-1">
                <AlertTriangle className="w-3 h-3" />
                SLA OVERDUE
              </span>
            )}
            {sla.urgent && !sla.expired && (
              <span className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-severity-medium-bg text-severity-medium-fg border border-severity-medium-border flex items-center gap-1">
                <Timer className="w-3 h-3" />
                SLA: {sla.text}
              </span>
            )}
          </div>

          {/* Precision Ops 5-Stage Incident Lifecycle Stepper */}
          <div className="mt-4 pt-3 border-t border-border-subtle">
            <div className="flex items-center justify-between gap-2 mb-2">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-text-tertiary">
                {t("cases.lifecycleStage")}
              </span>
              {c.status === "false_positive" && (
                <span className="text-[11px] font-mono text-status-disabled-fg">
                  {getStatusLabel("false_positive", t)}
                </span>
              )}
            </div>
            <ol className="grid grid-cols-5 gap-2">
              {LIFECYCLE_STAGES.map((stage, idx) => {
                const currentIdx = LIFECYCLE_STAGES.indexOf(c.status as CaseStatus);
                const isCurrent = c.status === stage;
                const isCompleted = currentIdx > idx;
                const canClick = (STATUS_TRANSITIONS[c.status] || []).includes(stage);
                return (
                  <li key={stage} className="min-w-0">
                    <button
                      type="button"
                      disabled={!canClick}
                      onClick={() => {
                        if (!canClick) return;
                        setPendingStage(stage);
                        setStatusModalOpen(true);
                      }}
                      className={cn(
                        "w-full flex items-center gap-2 px-2.5 py-2 rounded-lg border text-left transition-colors",
                        isCurrent
                          ? "bg-surface-active border-accent-500 text-text-primary font-semibold"
                          : isCompleted
                            ? "bg-status-resolved-bg/60 border-status-resolved-border text-status-resolved-fg"
                            : "bg-surface-ground/60 border-border-subtle text-text-tertiary",
                        canClick
                          ? "cursor-pointer hover:border-accent-500/60 hover:text-text-primary"
                          : "cursor-default"
                      )}
                    >
                      <span
                        className={cn(
                          "flex h-4 w-4 shrink-0 items-center justify-center rounded-full font-mono text-[10px]",
                          isCurrent
                            ? "bg-accent-600 text-white"
                            : isCompleted
                              ? "bg-status-resolved text-white"
                              : "bg-surface-hover text-text-tertiary border border-border-subtle"
                        )}
                      >
                        {isCompleted ? <Check className="w-2.5 h-2.5" /> : idx + 1}
                      </span>
                      <span className="text-xs truncate">{getStatusLabel(stage, t)}</span>
                    </button>
                  </li>
                );
              })}
            </ol>
          </div>
        </div>
      </div>

      <main className="max-w-[1600px] mx-auto px-4 sm:px-6 lg:px-8 py-6">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left column: Main content */}
          <div className="lg:col-span-2 space-y-6">
            {/* Case Info */}
            <section className="bg-surface-card rounded-xl border border-border-subtle p-5 shadow-subtle">
              <h2 className="text-sm font-semibold tracking-tight text-text-primary mb-3">
                {t("cases.details")}
              </h2>

              {c.description && (
                <div className="mb-4">
                  <p className="text-sm text-text-secondary whitespace-pre-wrap leading-relaxed">
                    {c.description}
                  </p>
                </div>
              )}

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
                <div>
                  <p className="text-xs text-text-tertiary dark:text-text-tertiary">
                    {t("cases.severity")}
                  </p>
                  <p className="text-sm font-medium text-text-primary dark:text-white capitalize">
                    {c.severity}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-text-tertiary dark:text-text-tertiary">
                    {t("cases.status")}
                  </p>
                  <p className="text-sm font-medium text-text-primary dark:text-white">
                    {getStatusLabel(c.status, t)}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-text-tertiary dark:text-text-tertiary">
                    {t("cases.assigned")}
                  </p>
                  <p className="text-sm font-medium text-text-primary dark:text-white flex items-center gap-1">
                    <User className="w-3.5 h-3.5 text-text-muted" />
                    {c.assigned_analyst_name || c.assigned_to || "—"}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-text-tertiary dark:text-text-tertiary">
                    {t("cases.sla")}
                  </p>
                  <p
                    className={cn(
                      "text-sm font-medium",
                      sla.expired
                        ? "text-severity-critical-fg"
                        : sla.urgent
                          ? "text-severity-medium-fg"
                          : "text-text-primary dark:text-white"
                    )}
                  >
                    {sla.text}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-text-tertiary dark:text-text-tertiary">
                    {t("cases.created")}
                  </p>
                  <p className="text-sm font-medium text-text-primary dark:text-white">
                    {formatDate(c.created_at, format)}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-text-tertiary dark:text-text-tertiary">
                    {t("cases.updated")}
                  </p>
                  <p className="text-sm font-medium text-text-primary dark:text-white">
                    {formatDate(c.updated_at, format)}
                  </p>
                </div>
              </div>

              {c.tags && c.tags.length > 0 && (
                <div className="mt-4 pt-4 border-t border-gray-100 dark:border-border-strong">
                  <div className="flex flex-wrap gap-1.5">
                    {c.tags.map((tag) => (
                      <span
                        key={tag}
                        className="px-2 py-0.5 rounded-full bg-surface-hover dark:bg-surface-active text-xs text-text-secondary dark:text-text-muted flex items-center gap-1"
                      >
                        <Tag className="w-3 h-3" />
                        {tag}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </section>

            {/* Status Action Bar */}
            <section className="bg-surface-card rounded-xl border border-border-subtle p-5">
              <h2 className="text-sm font-semibold text-text-primary mb-3">{t("cases.actions")}</h2>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  size="sm"
                  variant="primary"
                  onClick={() => {
                    setPendingStage("");
                    setStatusModalOpen(true);
                  }}
                >
                  {t("cases.transitionStatus")}
                </Button>
                {c.status !== "closed" && c.status !== "false_positive" && (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => setLinkAlertModalOpen(true)}
                    leftIcon={<LinkIcon className="w-3.5 h-3.5" />}
                  >
                    {t("cases.linkAlert")}
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="outline"
                  onClick={handleDelete}
                  leftIcon={<Trash2 className="w-3.5 h-3.5" />}
                  className="ml-auto text-severity-critical-fg border-severity-critical-border hover:bg-severity-critical-bg"
                >
                  {t("cases.delete")}
                </Button>
              </div>
              {c.resolution_note && (
                <div className="mt-3 p-3 bg-surface-ground border border-border-subtle rounded-lg">
                  <p className="text-xs font-medium text-text-tertiary mb-1">
                    {t("cases.resolutionNote")}
                  </p>
                  <p className="text-sm text-text-secondary">{c.resolution_note}</p>
                </div>
              )}
            </section>

            {/* Linked Alerts */}
            <section className="bg-surface-card rounded-xl border border-border-subtle p-5">
              <h2 className="text-sm font-semibold text-text-primary mb-3">
                {t("cases.linkedAlerts")} ({alerts?.length ?? 0})
              </h2>
              {!alerts || alerts.length === 0 ? (
                <p className="text-sm text-text-tertiary">{t("cases.noAlerts")}</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-left text-[11px] uppercase tracking-wider text-text-tertiary border-b border-border-subtle">
                        <th className="pb-2 font-semibold">{t("cases.alertId")}</th>
                        <th className="pb-2 font-semibold">{t("cases.title")}</th>
                        <th className="pb-2 font-semibold">{t("cases.severity")}</th>
                        <th className="pb-2 font-semibold">{t("cases.status")}</th>
                        <th className="pb-2 font-semibold text-right">{t("cases.actions")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {alerts.map((alert: CaseAlert) => (
                        <tr
                          key={alert.id}
                          className="border-b border-border-subtle/70 hover:bg-surface-hover transition-colors"
                        >
                          <td className="py-2.5 font-mono text-xs text-text-secondary tabular-nums">
                            #{alert.id}
                          </td>
                          <td className="py-2.5 max-w-[260px]">
                            <Link
                              href={`/alerts/${alert.id}`}
                              title={alert.title}
                              className="text-accent-600 dark:text-accent-400 hover:underline font-medium truncate block"
                            >
                              {alert.title}
                            </Link>
                          </td>
                          <td className="py-2.5">
                            <Badge severity={mapCaseSeverity(alert.severity) as any} size="xs" dot>
                              {alert.severity}
                            </Badge>
                          </td>
                          <td className="py-2.5 text-xs text-text-secondary">{alert.status}</td>
                          <td className="py-2.5 text-right">
                            <button
                              type="button"
                              onClick={() => handleUnlinkAlert(alert.id)}
                              className="p-1.5 rounded-md text-text-tertiary hover:text-severity-critical-fg hover:bg-severity-critical-bg transition-colors"
                              title={t("cases.unlink")}
                              aria-label={t("cases.unlink")}
                            >
                              <Unlink className="w-3.5 h-3.5" />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            {/* Comments */}
            <section className="bg-surface-card rounded-xl border border-border-subtle p-5">
              <h2 className="text-sm font-semibold text-text-primary mb-4">
                {t("cases.comments")} ({comments?.length ?? 0})
              </h2>

              {/* Comment input */}
              <div className="flex gap-2 mb-4">
                <input
                  type="text"
                  value={newComment}
                  onChange={(e) => setNewComment(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && handleAddComment()}
                  placeholder={t("cases.commentPlaceholder")}
                  className="flex-1 px-3 py-2 rounded-lg border border-border-default bg-surface-input text-sm text-text-primary placeholder:text-text-tertiary focus:outline-none focus:border-accent-500"
                />
                <Button
                  size="sm"
                  variant="primary"
                  onClick={handleAddComment}
                  disabled={submittingComment || !newComment.trim()}
                  leftIcon={<Send className="w-3.5 h-3.5" />}
                >
                  {t("common.submit")}
                </Button>
              </div>

              {/* Comments list */}
              <div className="space-y-3 max-h-96 overflow-y-auto custom-scrollbar">
                {!comments || comments.length === 0 ? (
                  <p className="text-sm text-text-tertiary">{t("cases.noComments")}</p>
                ) : (
                  comments.map((comment: CaseComment) => (
                    <div
                      key={comment.id}
                      className="p-3 bg-surface-ground border border-border-subtle rounded-lg"
                    >
                      <div className="flex items-center gap-2 mb-1">
                        <span className="text-xs font-medium text-text-primary">
                          {comment.username}
                        </span>
                        <span className="font-mono text-[11px] text-text-tertiary tabular-nums">
                          {formatDate(comment.created_at, format)}
                        </span>
                      </div>
                      <p className="text-sm text-text-secondary whitespace-pre-wrap">
                        {comment.content}
                      </p>
                    </div>
                  ))
                )}
              </div>
            </section>
          </div>

          {/* Right column: Timeline / Activity */}
          <div className="space-y-6">
            <section className="bg-surface-card rounded-xl border border-border-subtle p-5">
              <h2 className="text-sm font-semibold text-text-primary mb-4 flex items-center gap-2">
                <History className="w-4 h-4 text-text-tertiary" />
                {t("cases.timeline")}
              </h2>

              {!timeline || timeline.length === 0 ? (
                <p className="text-sm text-text-tertiary">{t("cases.noEvents")}</p>
              ) : (
                <div className="space-y-0">
                  {timeline.map((event: CaseTimelineEvent) => (
                    <div
                      key={event.id}
                      className="relative pl-5 pb-4 last:pb-0 border-l border-border-subtle"
                    >
                      <div className="absolute left-0 top-1 -translate-x-1/2 w-5 h-5 rounded-full bg-surface-card border border-border-default flex items-center justify-center">
                        {getTimelineIcon(event.event_type)}
                      </div>
                      <div className="ml-1">
                        <p className="text-xs text-text-secondary leading-relaxed">
                          {event.description}
                        </p>
                        {event.user && (
                          <p className="text-xs text-text-tertiary mt-0.5">by {event.user}</p>
                        )}
                        <p className="font-mono text-[10px] text-text-tertiary mt-0.5 tabular-nums">
                          {formatDate(event.timestamp, format)}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        </div>
      </main>

      {/* Modals */}
      <StatusModal
        isOpen={statusModalOpen}
        onClose={() => {
          setStatusModalOpen(false);
          setPendingStage("");
        }}
        currentStatus={c.status}
        initialStatus={pendingStage}
        onTransition={handleTransition}
        t={t}
      />
      <LinkAlertModal
        isOpen={linkAlertModalOpen}
        onClose={() => setLinkAlertModalOpen(false)}
        onLink={handleLinkAlert}
        t={t}
      />

      {/* Delete Confirmation Dialog */}
      <ConfirmDialog
        open={showDeleteConfirm}
        onCancel={() => setShowDeleteConfirm(false)}
        onConfirm={confirmDelete}
        title="Delete Case"
        description="Are you sure you want to delete this case? This cannot be undone."
        variant="danger"
        confirmText="Delete"
      />
    </div>
  );
}
