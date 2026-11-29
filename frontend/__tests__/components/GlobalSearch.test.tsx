import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, fireEvent } from "@testing-library/react";
import { GlobalSearch, OPEN_COPILOT_EVENT } from "@/components/GlobalSearch";

const mockPush = vi.fn();
const mockSetTheme = vi.fn();

vi.mock("@/i18n/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
}));

vi.mock("next-intl", () => ({
  useTranslations: () => (key: string) => key,
}));

vi.mock("@/lib/auth", () => ({
  loadAuthState: () => ({ user: { role: "admin" } }),
  isAdmin: () => true,
  isAnalystOrAdmin: () => true,
}));

vi.mock("@/stores/themeStore", () => ({
  useThemeStore: (selector: (s: { theme: string; setTheme: typeof mockSetTheme }) => unknown) =>
    selector({ theme: "dark", setTheme: mockSetTheme }),
}));

describe("GlobalSearch Command Palette", () => {
  beforeEach(() => {
    mockPush.mockReset();
    mockSetTheme.mockReset();
  });

  it("opens on Cmd+K, filters commands, and dispatches AI Copilot event", () => {
    const copilotSpy = vi.fn();
    window.addEventListener(OPEN_COPILOT_EVENT, copilotSpy);

    const { queryByRole, getByRole, getByText } = render(<GlobalSearch />);
    expect(queryByRole("dialog")).toBeNull();

    fireEvent.keyDown(document, { key: "k", metaKey: true });
    expect(getByRole("dialog")).toBeTruthy();

    fireEvent.click(getByText("openCopilot"));
    expect(copilotSpy).toHaveBeenCalledTimes(1);
    expect(queryByRole("dialog")).toBeNull();

    window.removeEventListener(OPEN_COPILOT_EVENT, copilotSpy);
  });

  it("navigates to a matching route from NAV_GROUPS", () => {
    const { getByRole, getByText } = render(<GlobalSearch />);
    fireEvent.keyDown(document, { key: "k", ctrlKey: true });

    const input = getByRole("textbox");
    fireEvent.change(input, { target: { value: "/alerts" } });

    fireEvent.click(getByText("alerts"));
    expect(mockPush).toHaveBeenCalledWith("/alerts");
  });
});
