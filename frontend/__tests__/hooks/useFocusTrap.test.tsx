import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, fireEvent } from "@testing-library/react";
import { useRef, useState } from "react";
import { useFocusTrap } from "@/hooks/useFocusTrap";

function TrapDialog({ isOpen, onClose }: { isOpen: boolean; onClose: () => void }) {
  const containerRef = useRef<HTMLDivElement>(null);
  useFocusTrap(isOpen, onClose, containerRef);
  return (
    <div ref={containerRef} role="dialog" aria-modal="true">
      <button type="button" data-testid="first-btn">
        First
      </button>
      <button type="button" data-testid="last-btn">
        Last
      </button>
    </div>
  );
}

describe("useFocusTrap", () => {
  const originalOffsetParent = Object.getOwnPropertyDescriptor(
    HTMLElement.prototype,
    "offsetParent"
  );

  beforeEach(() => {
    vi.spyOn(window, "requestAnimationFrame").mockImplementation((cb) => {
      cb(0);
      return 1;
    });
    vi.spyOn(window, "cancelAnimationFrame").mockImplementation(() => {});
    Object.defineProperty(HTMLElement.prototype, "offsetParent", {
      configurable: true,
      get() {
        return document.body;
      },
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    if (originalOffsetParent) {
      Object.defineProperty(HTMLElement.prototype, "offsetParent", originalOffsetParent);
    }
  });

  it("moves focus into dialog on open and restores focus when isOpen toggles false", () => {
    function Harness() {
      const [open, setOpen] = useState(false);
      return (
        <>
          <button type="button" data-testid="trigger" onClick={() => setOpen(true)}>
            Open
          </button>
          <TrapDialog isOpen={open} onClose={() => setOpen(false)} />
        </>
      );
    }

    const { getByTestId } = render(<Harness />);
    const trigger = getByTestId("trigger");
    trigger.focus();
    expect(document.activeElement).toBe(trigger);

    fireEvent.click(trigger);
    expect(document.activeElement).toBe(getByTestId("first-btn"));

    fireEvent.keyDown(document, { key: "Escape" });
    expect(document.activeElement).toBe(trigger);
  });

  it("restores focus to trigger element when dialog unmounts while open", () => {
    function ConditionalHarness() {
      const [open, setOpen] = useState(false);
      return (
        <>
          <button type="button" data-testid="trigger" onClick={() => setOpen(true)}>
            Open
          </button>
          {open && <TrapDialog isOpen={true} onClose={() => setOpen(false)} />}
        </>
      );
    }

    const { getByTestId } = render(<ConditionalHarness />);
    const trigger = getByTestId("trigger");
    trigger.focus();
    expect(document.activeElement).toBe(trigger);

    fireEvent.click(trigger);
    expect(document.activeElement).toBe(getByTestId("first-btn"));

    // Pressing Escape unmounts TrapDialog immediately while isOpen was still true
    fireEvent.keyDown(document, { key: "Escape" });
    expect(document.activeElement).toBe(trigger);
  });

  it("wraps Tab and Shift+Tab within dialog and preserves focus across onClose identity changes", () => {
    function RerenderHarness() {
      const [open, setOpen] = useState(false);
      const [tick, setTick] = useState(0);
      return (
        <>
          <button type="button" data-testid="trigger" onClick={() => setOpen(true)}>
            Open
          </button>
          <button type="button" data-testid="bump" onClick={() => setTick((v) => v + 1)}>
            {tick}
          </button>
          {open && (
            <TrapDialog
              isOpen={true}
              onClose={() => {
                setOpen(false);
              }}
            />
          )}
        </>
      );
    }

    const { getByTestId } = render(<RerenderHarness />);
    const trigger = getByTestId("trigger");
    trigger.focus();
    fireEvent.click(trigger);

    const first = getByTestId("first-btn");
    const last = getByTestId("last-btn");
    expect(document.activeElement).toBe(first);

    // Shift+Tab from first wraps to last
    fireEvent.keyDown(document, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(last);

    // Trigger parent re-render with a fresh inline onClose while staying focused on last
    fireEvent.click(getByTestId("bump"));
    last.focus();

    // Tab from last wraps to first
    fireEvent.keyDown(document, { key: "Tab" });
    expect(document.activeElement).toBe(first);

    // Escape still restores original trigger focus (not clobbered by rerender)
    fireEvent.keyDown(document, { key: "Escape" });
    expect(document.activeElement).toBe(trigger);
  });
});
