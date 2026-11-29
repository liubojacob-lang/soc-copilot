import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, fireEvent, waitFor } from "@testing-library/react";
import { CopilotDrawer } from "@/components/ai/CopilotDrawer";
import { OPEN_COPILOT_EVENT } from "@/components/GlobalSearch";

vi.mock("@/i18n/navigation", () => ({
  usePathname: () => "/alerts/1042",
  Link: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("next-intl", () => ({
  useTranslations: () => (key: string, params?: Record<string, string>) =>
    params?.id ? `${key}:${params.id}` : key,
}));

vi.mock("@/lib/csrf", () => ({
  ensureCSRFToken: vi.fn().mockResolvedValue("csrf"),
  addCSRFToken: (opts: RequestInit) => opts,
}));

vi.mock("@/lib/api/auth", () => ({
  getAuthHeaders: () => ({}),
}));

describe("CopilotDrawer", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    Element.prototype.scrollIntoView = vi.fn();
  });

  it("opens on custom event, displays route alert context, and streams SSE deltas", async () => {
    const encoder = new TextEncoder();
    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode('data: {"meta":{"routed_model":"glm-4-flash"}}\n\n'));
        controller.enqueue(encoder.encode('data: {"delta":"Risk is high. "}\n\n'));
        controller.enqueue(encoder.encode('data: {"delta":"Isolate host immediately."}\n\n'));
        controller.enqueue(encoder.encode('data: {"done":true}\n\n'));
        controller.close();
      },
    });

    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      body: stream,
    } as Response);

    const { getByRole, getByText } = render(<CopilotDrawer />);
    fireEvent(window, new CustomEvent(OPEN_COPILOT_EVENT));

    expect(getByRole("dialog")).toBeTruthy();
    expect(getByText("contextAlert:1042")).toBeTruthy();

    fireEvent.click(getByText("promptTriage"));

    await waitFor(() => {
      expect(getByText("Risk is high. Isolate host immediately.")).toBeTruthy();
    });
  });
});
