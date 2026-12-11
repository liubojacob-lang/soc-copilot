"use client";

/**
 * Import Alert Modal
 *
 * Supports:
 * - Format selection (Auto / CEF / Syslog / JSON / CSV)
 * - Text input (paste alert content)
 * - File upload (drag & drop .csv, .json, .txt, .log files)
 * - Parse preview → shows parsed alert fields in a table
 * - Confirm import → sends to API
 */

import { useState, useRef, useCallback, useEffect, useMemo, type DragEvent } from "react";
import { useTranslations } from "next-intl";
import {
  Upload,
  FileText,
  X,
  RefreshCw,
  CheckCircle,
  AlertTriangle,
  Eye,
  Trash2,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/Badge";
import { useToast } from "@/components/Toast";
import {
  previewBatchImport,
  importAlertsBatch,
  type AlertBatchImportPayload,
} from "@/lib/api/security-alerts";

// ── Types ──────────────────────────────────────────────

interface ImportAlertModalProps {
  open: boolean;
  onClose: () => void;
  onImportSuccess: () => void;
}

type ImportTab = "text" | "file";

interface PreviewRecord {
  [key: string]: unknown;
}

// ── Severity color map for preview ─────────────────────

function severityClass(severity: string): string {
  const m: Record<string, string> = {
    critical:
      "text-severity-critical-fg bg-severity-critical-bg border border-severity-critical-border",
    high: "text-severity-high-fg bg-severity-high-bg border border-severity-high-border",
    medium: "text-severity-medium-fg bg-severity-medium-bg border border-severity-medium-border",
    low: "text-severity-low-fg bg-severity-low-bg border border-severity-low-border",
    info: "text-severity-info-fg bg-severity-info-bg border border-severity-info-border",
  };
  return m[severity] || "text-severity-neutral-fg bg-severity-neutral-bg";
}

// ── Component ──────────────────────────────────────────

export default function ImportAlertModal({
  open,
  onClose,
  onImportSuccess,
}: ImportAlertModalProps) {
  const t = useTranslations("alerts.importModal");
  const tCommon = useTranslations("common");
  const tSeverity = useTranslations("severity");
  const { showToast } = useToast();

  const formatOptions = useMemo(
    () => [
      { value: "auto", label: t("autoDetect") },
      { value: "cef", label: "CEF" },
      { value: "syslog", label: "Syslog" },
      { value: "json", label: "JSON" },
      { value: "csv", label: "CSV" },
    ],
    [t]
  );

  const getSeverityLabel = useCallback(
    (sev: string) => {
      const normalized = sev.toLowerCase();
      if (
        normalized === "critical" ||
        normalized === "high" ||
        normalized === "medium" ||
        normalized === "low" ||
        normalized === "info"
      ) {
        return tSeverity(normalized);
      }
      return sev;
    },
    [tSeverity]
  );

  // State
  const [tab, setTab] = useState<ImportTab>("text");
  const [textContent, setTextContent] = useState("");
  const [format, setFormat] = useState("auto");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isDragOver, setIsDragOver] = useState(false);
  const [isPreviewing, setIsPreviewing] = useState(false);
  const [isImporting, setIsImporting] = useState(false);
  const [previewData, setPreviewData] = useState<PreviewRecord[]>([]);
  const [formatDetected, setFormatDetected] = useState("");
  const [totalParsed, setTotalParsed] = useState(0);

  const fileInputRef = useRef<HTMLInputElement>(null);

  // ── File handling ───────────────────────────────────

  const handleFileSelect = useCallback((file: File) => {
    setSelectedFile(file);
    setTab("file");
    const reader = new FileReader();
    reader.onload = (e) => {
      setTextContent((e.target?.result as string) || "");
    };
    reader.readAsText(file);
  }, []);

  const handleDrop = useCallback(
    (e: DragEvent<HTMLDivElement>) => {
      e.preventDefault();
      setIsDragOver(false);
      const file = e.dataTransfer.files[0];
      if (file) handleFileSelect(file);
    },
    [handleFileSelect]
  );

  const handleDragOver = useCallback((e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(true);
  }, []);

  const handleDragLeave = useCallback((e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(false);
  }, []);

  // ── Preview ──────────────────────────────────────────

  const handlePreview = useCallback(async () => {
    if (!textContent.trim()) {
      showToast(t("toastEnterContent"), "warning");
      return;
    }

    setIsPreviewing(true);
    setPreviewData([]);
    setFormatDetected("");
    setTotalParsed(0);

    try {
      const payload: AlertBatchImportPayload = {
        content: textContent,
        format,
        preview_only: true,
      };
      const result = await previewBatchImport(payload);
      const apiData = result as unknown as {
        data?: { preview?: PreviewRecord[]; format_detected?: string; total_parsed?: number };
      } | null;
      if (apiData?.data) {
        setPreviewData(apiData.data.preview || []);
        setFormatDetected(apiData.data.format_detected || "");
        setTotalParsed(apiData.data.total_parsed || 0);
        showToast(t("toastParsedSuccess", { count: apiData.data.total_parsed || 0 }), "success");
      } else {
        showToast(t("toastNoParsed"), "warning");
      }
    } catch (err) {
      showToast(
        t("toastPreviewFailed", {
          error: err instanceof Error ? err.message : t("unknownError"),
        }),
        "error"
      );
    } finally {
      setIsPreviewing(false);
    }
  }, [textContent, format, showToast, t]);

  // ── Import ───────────────────────────────────────────

  const handleImport = useCallback(async () => {
    if (!textContent.trim()) {
      showToast(t("toastEnterContent"), "warning");
      return;
    }

    setIsImporting(true);
    try {
      const payload: AlertBatchImportPayload = {
        content: textContent,
        format,
        preview_only: false,
      };
      const result = await importAlertsBatch(payload);
      const apiData = result as unknown as {
        data?: {
          total_created?: number;
          total_parsed?: number;
          errors?: Array<{ row: number; error: string }>;
        };
      } | null;
      if (apiData?.data) {
        const { total_created = 0, total_parsed = 0, errors = [] } = apiData.data;
        if (errors.length > 0) {
          showToast(
            t("toastImportedPartial", {
              created: total_created,
              parsed: total_parsed,
              errors: errors.length,
            }),
            "warning"
          );
        } else {
          showToast(t("toastImportedSuccess", { count: total_created }), "success");
        }
      }
      onImportSuccess();
      onClose();
    } catch (err) {
      showToast(
        t("toastImportFailed", {
          error: err instanceof Error ? err.message : t("unknownError"),
        }),
        "error"
      );
    } finally {
      setIsImporting(false);
    }
  }, [textContent, format, showToast, onImportSuccess, onClose, t]);

  // ── Clear ────────────────────────────────────────────

  const handleClear = useCallback(() => {
    setTextContent("");
    setSelectedFile(null);
    setPreviewData([]);
    setFormatDetected("");
    setTotalParsed(0);
    setFormat("auto");
  }, []);

  // Lock background scroll and listen for ESC key when open
  useEffect(() => {
    if (!open) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);

    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [open, onClose]);

  // ── Dismiss ──────────────────────────────────────────

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm animate-in fade-in duration-200"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {/* Modal */}
      <div
        className="relative bg-surface-card rounded-xl shadow-elevated border border-border-default max-w-2xl w-full max-h-[90vh] flex flex-col"
        onMouseDown={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-border-subtle">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-status-investigating-bg border border-status-investigating-border rounded-lg">
              <Upload className="w-5 h-5 text-status-investigating-fg" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-text-primary">{t("title")}</h2>
              <p className="text-xs text-text-tertiary">{t("subtitle")}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={tCommon("close")}
            className="p-1.5 text-text-tertiary hover:text-text-primary rounded-lg hover:bg-surface-hover transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {/* Tab Switcher */}
          <div className="flex items-center gap-1 bg-surface-ground border border-border-subtle rounded-lg p-1">
            <button
              type="button"
              onClick={() => setTab("text")}
              className={cn(
                "flex-1 flex items-center justify-center gap-2 px-3 py-2 text-sm font-medium rounded-md transition-colors",
                tab === "text"
                  ? "bg-surface-card text-text-primary shadow-subtle"
                  : "text-text-tertiary hover:text-text-primary"
              )}
            >
              <FileText className="w-4 h-4" />
              {t("pasteText")}
            </button>
            <button
              type="button"
              onClick={() => setTab("file")}
              className={cn(
                "flex-1 flex items-center justify-center gap-2 px-3 py-2 text-sm font-medium rounded-md transition-colors",
                tab === "file"
                  ? "bg-surface-card text-text-primary shadow-subtle"
                  : "text-text-tertiary hover:text-text-primary"
              )}
            >
              <Upload className="w-4 h-4" />
              {t("uploadFile")}
            </button>
          </div>

          {/* Format Selector */}
          <div className="flex items-center gap-2">
            <label className="text-sm font-medium text-text-secondary">{t("formatLabel")}</label>
            <select
              value={format}
              onChange={(e) => setFormat(e.target.value)}
              className="px-3 py-1.5 text-sm border border-border-default rounded-lg bg-surface-input text-text-primary focus:outline-none focus:ring-2 focus:ring-accent-500"
            >
              {formatOptions.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          {/* Text Area */}
          {tab === "text" && (
            <div>
              <textarea
                value={textContent}
                onChange={(e) => setTextContent(e.target.value)}
                placeholder={t("placeholder")}
                rows={8}
                className="w-full px-4 py-3 text-sm border border-border-default rounded-lg bg-surface-input text-text-primary placeholder:text-text-muted focus:outline-none focus:ring-2 focus:ring-accent-500 focus:border-transparent font-mono resize-y"
              />
              <p className="text-xs text-text-tertiary mt-1">
                {t("charCount", { count: textContent.length })}
              </p>
            </div>
          )}

          {/* File Upload Area */}
          {tab === "file" && (
            <div
              onDrop={handleDrop}
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              className={cn(
                "border-2 border-dashed rounded-lg p-8 text-center transition-colors cursor-pointer",
                isDragOver
                  ? "border-accent-500 bg-status-investigating-bg"
                  : selectedFile
                    ? "border-status-active-border bg-status-active-bg"
                    : "border-border-default hover:border-border-strong"
              )}
              onClick={() => fileInputRef.current?.click()}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv,.json,.txt,.log,.cef,.tsv"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) handleFileSelect(file);
                }}
                className="hidden"
              />
              {selectedFile ? (
                <div className="flex flex-col items-center gap-2">
                  <FileText className="w-10 h-10 text-status-active-fg" />
                  <p className="text-sm font-medium text-text-primary">{selectedFile.name}</p>
                  <p className="text-xs text-text-tertiary">
                    {(selectedFile.size / 1024).toFixed(1)} KB
                  </p>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setSelectedFile(null);
                      setTextContent("");
                    }}
                    className="text-xs text-status-failed-fg hover:opacity-80 underline"
                  >
                    {t("remove")}
                  </button>
                </div>
              ) : (
                <div className="flex flex-col items-center gap-2">
                  <Upload className="w-10 h-10 text-text-tertiary" />
                  <p className="text-sm text-text-secondary">{t("dragDropHint")}</p>
                  <p className="text-xs text-text-tertiary">{t("supportedExts")}</p>
                </div>
              )}
            </div>
          )}

          {/* Action Buttons */}
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={handlePreview}
              disabled={isPreviewing || !textContent.trim()}
              className={cn(
                "flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-lg transition-colors",
                "border border-border-default text-text-primary bg-surface-card",
                "hover:bg-surface-hover",
                "disabled:opacity-50 disabled:cursor-not-allowed"
              )}
            >
              <Eye className="w-4 h-4" />
              {isPreviewing ? t("parsing") : t("preview")}
            </button>

            <button
              type="button"
              onClick={handleImport}
              disabled={isImporting || !textContent.trim()}
              className={cn(
                "flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-lg transition-colors",
                "bg-accent-600 text-white hover:bg-accent-700",
                "disabled:opacity-50 disabled:cursor-not-allowed"
              )}
            >
              {isImporting ? (
                <>
                  <RefreshCw className="w-4 h-4 animate-spin" />
                  {t("importing")}
                </>
              ) : (
                <>
                  <CheckCircle className="w-4 h-4" />
                  {t("confirmImport")}
                </>
              )}
            </button>

            <button
              type="button"
              onClick={handleClear}
              className="flex items-center gap-1 px-3 py-2 text-sm text-text-tertiary hover:text-text-primary transition-colors"
            >
              <Trash2 className="w-4 h-4" />
              {t("clear")}
            </button>
          </div>

          {/* Preview Section */}
          {(isPreviewing || previewData.length > 0) && (
            <div className="border border-border-subtle rounded-lg overflow-hidden">
              {/* Preview header */}
              <div className="flex items-center justify-between px-4 py-2 bg-surface-ground border-b border-border-subtle">
                <div className="flex items-center gap-2">
                  <Eye className="w-4 h-4 text-text-tertiary" />
                  <span className="text-sm font-medium text-text-primary">{t("preview")}</span>
                  {formatDetected && <Badge severity="info">{formatDetected.toUpperCase()}</Badge>}
                  {totalParsed > 0 && (
                    <span className="text-xs text-text-tertiary">
                      {t("parsedCount", { count: totalParsed })}
                    </span>
                  )}
                </div>
              </div>

              {/* Loading skeleton */}
              {isPreviewing && (
                <div className="p-4 space-y-2">
                  {[1, 2, 3].map((i) => (
                    <div key={i} className="h-12 bg-surface-hover rounded animate-pulse" />
                  ))}
                </div>
              )}

              {/* Preview table */}
              {!isPreviewing && previewData.length > 0 && (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="bg-surface-ground">
                      <tr>
                        <th className="px-3 py-2 text-left text-xs font-semibold text-text-tertiary uppercase tracking-wider">
                          #
                        </th>
                        <th className="px-3 py-2 text-left text-xs font-semibold text-text-tertiary uppercase tracking-wider">
                          {t("colTitle")}
                        </th>
                        <th className="px-3 py-2 text-left text-xs font-semibold text-text-tertiary uppercase tracking-wider">
                          {t("colSeverity")}
                        </th>
                        <th className="px-3 py-2 text-left text-xs font-semibold text-text-tertiary uppercase tracking-wider">
                          {t("colSource")}
                        </th>
                        <th className="px-3 py-2 text-left text-xs font-semibold text-text-tertiary uppercase tracking-wider">
                          {t("colEventType")}
                        </th>
                        <th className="px-3 py-2 text-left text-xs font-semibold text-text-tertiary uppercase tracking-wider">
                          {t("colSourceIp")}
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border-subtle">
                      {previewData.slice(0, 20).map((item, idx) => (
                        <tr key={idx} className="hover:bg-surface-hover transition-colors">
                          <td className="px-3 py-2 text-text-tertiary text-xs">{idx + 1}</td>
                          <td className="px-3 py-2 max-w-[200px]">
                            <span className="text-text-primary truncate block">
                              {String(item.title || "-")}
                            </span>
                          </td>
                          <td className="px-3 py-2 whitespace-nowrap">
                            <span
                              className={cn(
                                "inline-flex px-2 py-0.5 rounded text-xs font-medium",
                                severityClass(String(item.severity || "info"))
                              )}
                            >
                              {getSeverityLabel(String(item.severity || "info"))}
                            </span>
                          </td>
                          <td className="px-3 py-2 text-text-secondary text-xs">
                            {String(item.source || "-")}
                          </td>
                          <td className="px-3 py-2 text-text-secondary text-xs">
                            {String(item.event_type || "-")}
                          </td>
                          <td className="px-3 py-2">
                            {item.source_ip ? (
                              <code className="text-xs bg-surface-ground border border-border-subtle px-1.5 py-0.5 rounded text-text-primary font-mono">
                                {String(item.source_ip)}
                              </code>
                            ) : (
                              <span className="text-text-tertiary text-xs">-</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {previewData.length > 20 && (
                    <div className="px-4 py-2 text-xs text-text-tertiary bg-surface-ground border-t border-border-subtle">
                      {t("showingPreviewLimit", { total: previewData.length })}
                    </div>
                  )}
                </div>
              )}

              {/* Empty preview */}
              {!isPreviewing && previewData.length === 0 && (
                <div className="flex flex-col items-center justify-center py-8 text-center">
                  <AlertTriangle className="w-8 h-8 text-text-tertiary mb-2" />
                  <p className="text-sm text-text-secondary">{t("noParsedHint")}</p>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t border-border-subtle flex items-center justify-between">
          <p className="text-xs text-text-tertiary">{t("footerSupported")}</p>
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-medium text-text-secondary hover:text-text-primary border border-border-default rounded-lg hover:bg-surface-hover transition-colors"
          >
            {tCommon("close")}
          </button>
        </div>
      </div>
    </div>
  );
}
