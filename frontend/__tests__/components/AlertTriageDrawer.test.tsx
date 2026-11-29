import { describe, it, expect, vi } from "vitest";
import { render, fireEvent } from "@testing-library/react";
import { AlertTriageDrawer } from "@/app/[locale]/alerts/components/AlertTriageDrawer";
import type { SecurityAlertItem } from "@/lib/api";

vi.mock("next-intl", () => ({
  useTranslations: () => (key: string) => key,
  useFormatter: () => ({
    dateTime: () => "2026-11-26 22:00",
  }),
}));

vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("@/hooks/useAlerts", () => ({
  useAlertDetail: () => ({ data: undefined }),
}));

const sampleAlert: SecurityAlertItem = {
  id: 1042,
  title: "Suspicious LSASS memory access",
  description: "Detected credential dumping attempt on FIN-DB-01",
  severity: "critical",
  status: "new",
  source: "wazuh-edr",
  agent_name: "FIN-DB-01.corp",
  source_ip: "10.24.8.19",
  destination_ip: "185.220.101.47",
  rule_id: "100301",
  created_at: "2026-11-26T14:00:00Z",
  iocs: [
    { type: "ip", value: "185.220.101.47", reputation: "malicious" },
    { type: "domain", value: "evil.example", reputation: "suspicious" },
  ],
  raw_data: {
    pipeline: {
      ai_triage: {
        summary: "High confidence credential dumping followed by external Tor egress.",
        confidence: 0.96,
      },
    },
  },
} as unknown as SecurityAlertItem;

describe("AlertTriageDrawer", () => {
  it("renders alert metadata, AI pre-triage summary, IOC chips, and full detail link", () => {
    const onClose = vi.fn();
    const onStatusChange = vi.fn();
    const onEscalateToCase = vi.fn();
    const onAddNote = vi.fn();

    const { getAllByText, getAllByRole } = render(
      <AlertTriageDrawer
        alert={sampleAlert}
        currentIndex={0}
        queueLength={3}
        onClose={onClose}
        onStatusChange={onStatusChange}
        onEscalateToCase={onEscalateToCase}
        onAddNote={onAddNote}
      />
    );

    expect(getAllByText("Suspicious LSASS memory access").length).toBeGreaterThan(0);
    expect(
      getAllByText("High confidence credential dumping followed by external Tor egress.").length
    ).toBeGreaterThan(0);
    expect(getAllByText("96%").length).toBeGreaterThan(0);
    expect(getAllByText("185.220.101.47").length).toBeGreaterThan(0);
    expect(getAllByText("FIN-DB-01.corp").length).toBeGreaterThan(0);

    const links = getAllByRole("link");
    expect(links.some((a) => a.getAttribute("href") === "/alerts/1042")).toBe(true);
  });

  it("invokes quick status update, escalate, and close callbacks", () => {
    const onClose = vi.fn();
    const onStatusChange = vi.fn();
    const onEscalateToCase = vi.fn();
    const onAddNote = vi.fn();

    const { getAllByText, getAllByLabelText } = render(
      <AlertTriageDrawer
        alert={sampleAlert}
        currentIndex={0}
        queueLength={2}
        onClose={onClose}
        onStatusChange={onStatusChange}
        onEscalateToCase={onEscalateToCase}
        onAddNote={onAddNote}
      />
    );

    fireEvent.click(getAllByText("batch.resolve")[0]);
    expect(onStatusChange).toHaveBeenCalledWith(1042, "resolved");

    fireEvent.click(getAllByText("triage.escalateToCase")[0]);
    expect(onEscalateToCase).toHaveBeenCalledWith(sampleAlert);

    fireEvent.click(getAllByLabelText("triage.closePanel")[0]);
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
