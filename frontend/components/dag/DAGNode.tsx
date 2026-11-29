"use client";

import React from "react";
import { Handle, Position, NodeProps } from "reactflow";
import {
  Clock,
  CheckCircle,
  XCircle,
  AlertTriangle,
  SkipForward,
  Loader2,
  CircleDot,
} from "lucide-react";
import { useTranslations } from "next-intl";
import { cn } from "@/lib/utils";

export type NodeData = {
  label: string;
  stepId: string;
  status: "pending" | "running" | "success" | "failed" | "skipped" | "waiting_approval";
  duration?: number;
  error?: string;
  output?: Record<string, any>;
};

interface StatusStyle {
  topBar: string;
  border: string;
  badgeBg: string;
  badgeFg: string;
  icon: React.ReactNode;
}

const statusConfig: Record<NodeData["status"], StatusStyle> = {
  pending: {
    topBar: "bg-border-strong",
    border: "border-border-default",
    badgeBg: "bg-surface-hover",
    badgeFg: "text-text-secondary",
    icon: <CircleDot className="w-3.5 h-3.5 text-text-tertiary shrink-0" />,
  },
  running: {
    topBar: "bg-status-investigating",
    border: "border-status-investigating-border",
    badgeBg: "bg-status-investigating-bg",
    badgeFg: "text-status-investigating-fg",
    icon: <Loader2 className="w-3.5 h-3.5 animate-spin text-status-investigating-fg shrink-0" />,
  },
  success: {
    topBar: "bg-status-resolved",
    border: "border-status-resolved-border",
    badgeBg: "bg-status-resolved-bg",
    badgeFg: "text-status-resolved-fg",
    icon: <CheckCircle className="w-3.5 h-3.5 text-status-resolved-fg shrink-0" />,
  },
  failed: {
    topBar: "bg-status-failed",
    border: "border-status-failed-border",
    badgeBg: "bg-status-failed-bg",
    badgeFg: "text-status-failed-fg",
    icon: <XCircle className="w-3.5 h-3.5 text-status-failed-fg shrink-0" />,
  },
  skipped: {
    topBar: "bg-status-disabled",
    border: "border-border-subtle",
    badgeBg: "bg-status-disabled-bg",
    badgeFg: "text-status-disabled-fg",
    icon: <SkipForward className="w-3.5 h-3.5 text-status-disabled-fg shrink-0" />,
  },
  waiting_approval: {
    topBar: "bg-status-pending",
    border: "border-status-pending-border",
    badgeBg: "bg-status-pending-bg",
    badgeFg: "text-status-pending-fg",
    icon: <AlertTriangle className="w-3.5 h-3.5 text-status-pending-fg shrink-0" />,
  },
};

export const DAGNode = React.memo(function DAGNode({ data, selected }: NodeProps<NodeData>) {
  const t = useTranslations("dag");
  const config = statusConfig[data.status] || statusConfig.pending;

  const formatDuration = (ms?: number): string => {
    if (!ms) return "";
    if (ms < 1000) return `${ms}ms`;
    if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`;
    return `${(ms / 60000).toFixed(1)}m`;
  };

  return (
    <div
      className={cn(
        "relative rounded-xl border bg-surface-card min-w-[196px] max-w-[256px] overflow-hidden shadow-subtle transition-all duration-150",
        config.border,
        selected && "ring-2 ring-accent-500/70 border-accent-500"
      )}
    >
      {/* 3px Precision Ops top status bar */}
      <div className={cn("h-[3px] w-full", config.topBar)} aria-hidden="true" />

      {/* Input Handle */}
      <Handle
        type="target"
        position={Position.Top}
        className="!w-2.5 !h-2.5 !bg-accent-500 !border-2 !border-surface-card"
      />

      <div className="px-3.5 py-2.5 space-y-1.5">
        {/* Header */}
        <div className="flex items-center gap-2">
          {config.icon}
          <span className="font-semibold text-xs text-text-primary truncate flex-1">
            {data.label}
          </span>
        </div>

        {/* Step ID + Duration */}
        <div className="flex items-center justify-between gap-2 text-[11px]">
          <span className="font-mono text-text-tertiary truncate">{data.stepId}</span>
          {data.duration && data.status !== "running" && (
            <span
              className={cn(
                "inline-flex items-center gap-1 px-1.5 py-0.5 rounded font-mono text-[10px] tabular-nums shrink-0",
                config.badgeBg,
                config.badgeFg
              )}
            >
              <Clock className="w-2.5 h-2.5" />
              {formatDuration(data.duration)}
            </span>
          )}
        </div>

        {/* Error Message */}
        {data.status === "failed" && data.error && (
          <div
            className="mt-1 px-2 py-1 rounded-md bg-status-failed-bg text-[11px] text-status-failed-fg truncate"
            title={data.error}
          >
            {data.error}
          </div>
        )}

        {/* Output Preview */}
        {data.output && Object.keys(data.output).length > 0 && data.status === "success" && (
          <details className="pt-1 text-[11px]">
            <summary className="cursor-pointer text-text-tertiary hover:text-text-secondary transition-colors">
              {t("output")}
            </summary>
            <pre className="mt-1.5 p-2 rounded-md border border-border-subtle bg-surface-ground font-mono text-[10px] text-text-secondary overflow-auto max-h-24 custom-scrollbar">
              {JSON.stringify(data.output, null, 2)}
            </pre>
          </details>
        )}
      </div>

      {/* Output Handle */}
      <Handle
        type="source"
        position={Position.Bottom}
        className="!w-2.5 !h-2.5 !bg-accent-500 !border-2 !border-surface-card"
      />
    </div>
  );
});

export default DAGNode;
