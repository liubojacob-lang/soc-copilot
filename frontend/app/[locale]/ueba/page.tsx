"use client";

import { useState, useEffect } from "react";
import { useFormatter, useTranslations } from "next-intl";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/common/PageHeader";
import { ErrorDisplay } from "@/components/common/ErrorDisplay";
import { StatCard } from "@/components/dashboard/StatCard";
import { Badge, type Severity } from "@/components/ui/Badge";
import { Users, AlertTriangle, TrendingUp, Shield, Activity } from "lucide-react";

interface UEBADashboard {
  total_users: number;
  high_risk_count: number;
  anomaly_count_24h: number;
  avg_risk_score: number;
  top_risk_factors: Array<{ factor: string; count: number }>;
  recent_anomalies: Array<{
    username: string;
    user: string;
    type: string;
    severity: string;
    timestamp: string;
    detected_at: string;
    description: string;
  }>;
  summary: {
    total_users_monitored: number;
    high_risk_users: number;
    anomalies_detected_24h: number;
    critical_alerts: number;
  };
}

interface UEBARiskUser {
  username: string;
  risk_score: number;
  risk_level: string;
  department: string;
  last_activity: string;
  anomalies: number;
  anomaly_count: number;
}

function getRiskSeverity(score: number): Severity {
  if (score >= 80) return "critical";
  if (score >= 60) return "high";
  if (score >= 30) return "medium";
  return "success";
}

function getRiskTextClass(score: number): string {
  if (score >= 80) return "text-severity-critical-fg";
  if (score >= 60) return "text-severity-high-fg";
  if (score >= 30) return "text-severity-medium-fg";
  return "text-status-resolved-fg";
}

export default function UEBAPage() {
  const t = useTranslations("uebaPage");
  const format = useFormatter();
  const tCommon = useTranslations("common");
  const tRiskFactors = useTranslations("uebaPage.riskFactors");
  const tRiskLevel = useTranslations("uebaPage.riskLevel");
  const [mounted, setMounted] = useState(false);
  const [dashboard, setDashboard] = useState<UEBADashboard | null>(null);
  const [loadError, setLoadError] = useState<Error | null>(null);
  const [highRiskUsers, setHighRiskUsers] = useState<UEBARiskUser[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setMounted(true);
    void loadDashboard();
    void loadHighRiskUsers();
  }, []);

  const loadDashboard = async () => {
    try {
      const response = await api.get("/api/ueba/dashboard");
      setDashboard(response as UEBADashboard);
      setLoadError(null);
    } catch (e) {
      console.error("Failed to load dashboard:", e);
      setLoadError(e instanceof Error ? e : new Error(String(e)));
    }
  };

  const loadHighRiskUsers = async () => {
    try {
      const response = await api.get("/api/ueba/high-risk-users?limit=10");
      setHighRiskUsers((response as { users: UEBARiskUser[] }).users || []);
    } catch (e) {
      console.error("Failed to load high risk users:", e);
    } finally {
      setLoading(false);
    }
  };

  if (!mounted) return null;

  return (
    <div className="min-h-screen bg-surface-ground">
      <PageHeader title={t("title")} subtitle={t("subtitle")} />

      <main className="max-w-[1600px] mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-6">
        {loadError && <ErrorDisplay error={loadError} onRetry={loadDashboard} compact />}

        {/* Precision Ops KPI Cards */}
        {dashboard && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard
              title={t("monitoredUsers")}
              value={dashboard.summary.total_users_monitored}
              icon={<Users className="w-4 h-4" />}
              variant="blue"
            />
            <StatCard
              title={t("highRiskUsers")}
              value={dashboard.summary.high_risk_users}
              icon={<AlertTriangle className="w-4 h-4" />}
              variant="red"
            />
            <StatCard
              title={t("anomalies24h")}
              value={dashboard.summary.anomalies_detected_24h}
              icon={<Activity className="w-4 h-4" />}
              variant="amber"
            />
            <StatCard
              title={t("criticalAlerts")}
              value={dashboard.summary.critical_alerts}
              icon={<Shield className="w-4 h-4" />}
              variant="red"
            />
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* High Risk Users */}
          <div className="lg:col-span-2">
            <div className="bg-surface-card rounded-xl border border-border-subtle overflow-hidden">
              <div className="px-5 py-3.5 border-b border-border-subtle flex items-center justify-between">
                <h2 className="text-sm font-semibold text-text-primary flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-severity-critical-fg" />
                  {t("highRiskUsersSection")}
                </h2>
                <span className="font-mono text-xs text-text-tertiary tabular-nums">
                  {highRiskUsers.length}
                </span>
              </div>
              <div className="p-4">
                {loading ? (
                  <div className="text-center py-10 text-xs text-text-tertiary">
                    {tCommon("loading")}
                  </div>
                ) : highRiskUsers.length === 0 ? (
                  <div className="text-center py-10 text-xs text-text-tertiary">
                    {t("noHighRiskUsers")}
                  </div>
                ) : (
                  <div className="divide-y divide-border-subtle">
                    {highRiskUsers.map((user, index) => (
                      <div
                        key={`${user.username}-${index}`}
                        className="flex items-center justify-between gap-4 py-3 first:pt-1 last:pb-1 px-2 -mx-2 rounded-lg hover:bg-surface-hover transition-colors"
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <div className="w-9 h-9 rounded-lg bg-surface-ground border border-border-subtle flex items-center justify-center shrink-0">
                            <span className="font-mono text-xs font-semibold text-text-secondary">
                              {user.username.charAt(0).toUpperCase()}
                            </span>
                          </div>
                          <div className="min-w-0">
                            <p className="font-mono text-sm font-medium text-text-primary truncate">
                              {user.username}
                            </p>
                            <p className="text-xs text-text-tertiary mt-0.5">
                              {t("anomalousBehaviors", { count: user.anomaly_count })}
                            </p>
                          </div>
                        </div>
                        <div className="flex items-center gap-4 shrink-0">
                          <div className="text-right">
                            <p
                              className={`font-mono text-base font-semibold tabular-nums ${getRiskTextClass(user.risk_score)}`}
                            >
                              {user.risk_score.toFixed(1)}
                            </p>
                            <p className="text-[11px] text-text-tertiary">{t("riskScore")}</p>
                          </div>
                          <Badge severity={getRiskSeverity(user.risk_score)} size="xs" dot>
                            {user.risk_level === "high"
                              ? tRiskLevel("high")
                              : user.risk_level === "medium"
                                ? tRiskLevel("medium")
                                : tRiskLevel("low")}
                          </Badge>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Sidebar */}
          <div className="space-y-5">
            {/* Top Risk Factors */}
            {dashboard && (
              <div className="bg-surface-card rounded-xl border border-border-subtle p-4">
                <h3 className="text-sm font-semibold text-text-primary mb-3">
                  {t("topRiskFactors")}
                </h3>
                <div className="space-y-2.5">
                  {dashboard.top_risk_factors.map((factor, index) => (
                    <div
                      key={`${factor.factor}-${index}`}
                      className="flex items-center justify-between text-xs py-1 border-b border-border-subtle/60 last:border-0"
                    >
                      <span className="text-text-secondary">
                        {factor.factor === "off_hours_login"
                          ? t("offHoursLogin")
                          : factor.factor === "unusual_data_access"
                            ? tRiskFactors("unusualDataAccess")
                            : factor.factor === "geolocation_anomaly"
                              ? tRiskFactors("geolocationAnomaly")
                              : factor.factor}
                      </span>
                      <span className="font-mono font-semibold text-text-primary tabular-nums">
                        {factor.count} {t("times")}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Recent Anomalies */}
            {dashboard && dashboard.recent_anomalies.length > 0 && (
              <div className="bg-surface-card rounded-xl border border-border-subtle p-4">
                <h3 className="text-sm font-semibold text-text-primary mb-3">
                  {t("recentAnomalies")}
                </h3>
                <div className="space-y-2.5">
                  {dashboard.recent_anomalies.map((anomaly, index) => (
                    <div
                      key={`${anomaly.username}-${index}`}
                      className="p-3 bg-severity-critical-bg rounded-lg border border-severity-critical-border"
                    >
                      <div className="flex items-center gap-2 mb-1">
                        <AlertTriangle className="w-3.5 h-3.5 text-severity-critical-fg shrink-0" />
                        <span className="font-mono text-xs font-semibold text-severity-critical-fg truncate">
                          {anomaly.username}
                        </span>
                      </div>
                      <p className="text-xs text-text-primary">
                        {anomaly.type === "off_hours_login" ? t("offHoursLogin") : anomaly.type}
                      </p>
                      <p className="font-mono text-[11px] text-text-tertiary mt-1 tabular-nums">
                        {format.dateTime(new Date(anomaly.detected_at), {
                          dateStyle: "medium",
                          timeStyle: "medium",
                        })}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* ML Info */}
            <div className="bg-ai-bg rounded-xl p-4 border border-ai-border">
              <h4 className="text-xs font-semibold text-ai-fg mb-1.5 flex items-center gap-1.5">
                <TrendingUp className="w-3.5 h-3.5" />
                {t("mlPowered.title")}
              </h4>
              <p className="text-xs text-text-secondary leading-relaxed">
                {t("mlPowered.description")}
              </p>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
