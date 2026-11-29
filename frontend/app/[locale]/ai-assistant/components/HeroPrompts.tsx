"use client";

import React from "react";
import { ShieldAlert, Terminal, FileCheck2, Cpu, Sparkles, ArrowUpRight } from "lucide-react";
import { useTranslations } from "next-intl";

interface HeroPromptsProps {
  onSelectPrompt: (prompt: string) => void;
  disabled?: boolean;
  activeModelName?: string | null;
}

const SCENARIO_CONFIG = [
  {
    key: "alert" as const,
    icon: ShieldAlert,
    iconClass:
      "bg-severity-critical-bg text-severity-critical-fg border border-severity-critical-border",
    tagClass:
      "bg-severity-critical-bg text-severity-critical-fg border border-severity-critical-border",
  },
  {
    key: "reverse" as const,
    icon: Terminal,
    iconClass:
      "bg-status-investigating-bg text-status-investigating-fg border border-status-investigating-border",
    tagClass:
      "bg-status-investigating-bg text-status-investigating-fg border border-status-investigating-border",
  },
  {
    key: "attack" as const,
    icon: FileCheck2,
    iconClass: "bg-ai-bg text-ai-fg border border-ai-border",
    tagClass: "bg-ai-bg text-ai-fg border border-ai-border",
  },
  {
    key: "playbook" as const,
    icon: Cpu,
    iconClass: "bg-status-active-bg text-status-active-fg border border-status-active-border",
    tagClass: "bg-status-active-bg text-status-active-fg border border-status-active-border",
  },
];

export function HeroPrompts({ onSelectPrompt, disabled, activeModelName }: HeroPromptsProps) {
  const t = useTranslations("aiAssistant.hero");

  return (
    <div className="flex-1 flex flex-col items-center justify-center max-w-3xl mx-auto px-4 py-8 animate-fadeIn">
      {/* Precision Ops Hero Header */}
      <div className="text-center mb-7 space-y-2.5">
        <div className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-ai-bg text-ai-fg border border-ai-border shadow-subtle">
          <Sparkles className="w-5 h-5" />
        </div>
        <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-text-primary">
          {t("title")}
        </h1>
        <p className="text-xs sm:text-sm text-text-secondary max-w-lg mx-auto leading-relaxed">
          {activeModelName
            ? t("subtitleWithModel", { model: activeModelName })
            : t("subtitleDefault")}
        </p>
      </div>

      {/* Scenario Cards Grid (2x2) - Clean Neutral Surface + Semantic Accents */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 w-full">
        {SCENARIO_CONFIG.map((item) => {
          const Icon = item.icon;
          const title = t(`scenarios.${item.key}.title`);
          const desc = t(`scenarios.${item.key}.desc`);
          const tag = t(`scenarios.${item.key}.tag`);
          const prompt = t(`scenarios.${item.key}.prompt`);

          return (
            <button
              type="button"
              key={item.key}
              disabled={disabled}
              onClick={() => onSelectPrompt(prompt)}
              className="group text-left p-4 rounded-xl border border-border-subtle bg-surface-card hover:border-border-strong hover:bg-surface-hover/50 transition-all duration-150 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              <div className="flex items-start justify-between mb-2.5">
                <div className="flex items-center gap-2">
                  <div
                    className={`flex h-7 w-7 items-center justify-center rounded-lg ${item.iconClass}`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                  </div>
                  <span
                    className={`text-[10px] font-medium px-2 py-0.5 rounded-md leading-tight ${item.tagClass}`}
                  >
                    {tag}
                  </span>
                </div>
                <ArrowUpRight className="w-4 h-4 text-text-tertiary group-hover:text-text-primary group-hover:translate-x-0.5 group-hover:-translate-y-0.5 transition-all" />
              </div>
              <h3 className="font-semibold text-sm text-text-primary mb-1 group-hover:text-accent-600 dark:group-hover:text-accent-400 transition-colors">
                {title}
              </h3>
              <p className="text-xs text-text-secondary line-clamp-2 leading-relaxed">{desc}</p>
            </button>
          );
        })}
      </div>
    </div>
  );
}
