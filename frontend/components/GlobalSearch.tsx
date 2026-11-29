"use client";

import { useState, useEffect, useCallback, useMemo, useRef } from "react";
import { useRouter } from "@/i18n/navigation";
import { useTranslations } from "next-intl";
import { Search, X, Sparkles, Sun, Moon, PlusCircle, CornerDownLeft } from "lucide-react";
import { isAdmin, isAnalystOrAdmin, loadAuthState } from "@/lib/auth";
import { NAV_GROUPS, isVisible } from "@/lib/navigation";
import { useThemeStore } from "@/stores/themeStore";
import { useFocusTrap } from "@/hooks/useFocusTrap";
import { cn } from "@/lib/utils";

interface CommandItem {
  id: string;
  section: "actions" | "navigation";
  title: string;
  hint: string;
  keywords?: string;
  icon: React.ReactNode;
  onSelect: () => void;
}

export const OPEN_COPILOT_EVENT = "soc:open-copilot";

export function GlobalSearch() {
  const router = useRouter();
  const tNav = useTranslations("navigation");
  const tCmd = useTranslations("commandPalette");
  const theme = useThemeStore((s) => s.theme);
  const setTheme = useThemeStore((s) => s.setTheme);

  const [isOpen, setIsOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const dialogRef = useRef<HTMLDivElement>(null);

  const close = useCallback(() => {
    setIsOpen(false);
    setQuery("");
  }, []);

  useFocusTrap(isOpen, close, dialogRef);

  const items: CommandItem[] = useMemo(() => {
    const user = loadAuthState()?.user ?? null;
    const admin = isAdmin(user);
    const analyst = admin || isAnalystOrAdmin(user);

    const actions: CommandItem[] = [
      {
        id: "action-copilot",
        section: "actions",
        title: tCmd("openCopilot"),
        hint: "⌘.",
        keywords: "ai copilot assistant chat",
        icon: <Sparkles className="w-4 h-4 text-ai-fg" />,
        onSelect: () => {
          close();
          window.dispatchEvent(new CustomEvent(OPEN_COPILOT_EVENT));
        },
      },
      {
        id: "action-theme",
        section: "actions",
        title: tCmd("toggleTheme"),
        hint: theme === "dark" ? "Light" : "Dark",
        keywords: "theme dark light",
        icon: theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />,
        onSelect: () => {
          setTheme(theme === "dark" ? "light" : "dark");
          close();
        },
      },
      {
        id: "action-new-playbook",
        section: "actions",
        title: tCmd("newPlaybook"),
        hint: "/playbooks/create",
        keywords: "soar playbook create workflow",
        icon: <PlusCircle className="w-4 h-4" />,
        onSelect: () => {
          router.push("/playbooks/create");
          close();
        },
      },
    ];

    const navItems: CommandItem[] = [];
    for (const group of NAV_GROUPS) {
      for (const nav of group.items) {
        if (!isVisible(nav, admin, analyst)) continue;
        const Icon = nav.icon;
        navItems.push({
          id: `nav-${nav.path}`,
          section: "navigation",
          title: tNav(nav.key as never),
          hint: nav.path,
          keywords: `${nav.key} ${nav.path}`,
          icon: <Icon className="w-4 h-4" />,
          onSelect: () => {
            router.push(nav.path);
            close();
          },
        });
      }
    }

    return [...actions, ...navItems];
  }, [tNav, tCmd, theme, setTheme, router, close, isOpen]);

  const filteredItems = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.title.toLowerCase().includes(q) ||
        item.hint.toLowerCase().includes(q) ||
        (item.keywords && item.keywords.toLowerCase().includes(q))
    );
  }, [items, query]);

  const actionItems = filteredItems.filter((i) => i.section === "actions");
  const navItems = filteredItems.filter((i) => i.section === "navigation");
  const flatOrdered = useMemo(() => [...actionItems, ...navItems], [actionItems, navItems]);

  const handleGlobalKeyDown = useCallback((e: KeyboardEvent) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      setIsOpen((prev) => !prev);
    }
  }, []);

  useEffect(() => {
    document.addEventListener("keydown", handleGlobalKeyDown);
    return () => document.removeEventListener("keydown", handleGlobalKeyDown);
  }, [handleGlobalKeyDown]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query, isOpen]);

  const handleKeyNavigation = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIndex((i) => (i + 1) % (flatOrdered.length || 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIndex((i) => (i - 1 + flatOrdered.length) % (flatOrdered.length || 1));
    } else if (e.key === "Enter" && flatOrdered[selectedIndex]) {
      e.preventDefault();
      flatOrdered[selectedIndex].onSelect();
    }
  };

  if (!isOpen) return null;

  let runningIdx = 0;

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center pt-[12vh] px-4">
      <div
        className="fixed inset-0 bg-black/50 dark:bg-black/70 backdrop-blur-[2px]"
        onClick={close}
        aria-hidden="true"
      />
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-label={tCmd("brand")}
        className="relative w-full max-w-xl bg-surface-card border border-border-default rounded-xl shadow-lg overflow-hidden z-10"
      >
        <div className="flex items-center gap-3 px-4 py-3 border-b border-border-subtle">
          <Search className="w-4 h-4 text-text-tertiary shrink-0" />
          <input
            type="text"
            autoFocus
            aria-label={tCmd("placeholder")}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyNavigation}
            placeholder={tCmd("placeholder")}
            className="flex-1 bg-transparent outline-none text-sm text-text-primary placeholder:text-text-tertiary"
          />
          <kbd className="hidden sm:inline-flex items-center px-1.5 py-0.5 text-[10px] font-mono text-text-tertiary bg-surface-ground border border-border-subtle rounded">
            ESC
          </kbd>
          <button
            type="button"
            onClick={close}
            className="p-1 rounded-md text-text-tertiary hover:text-text-primary hover:bg-surface-hover transition-colors sm:hidden"
            aria-label={tCmd("close")}
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {flatOrdered.length > 0 ? (
          <div className="max-h-96 overflow-y-auto p-2 space-y-2 custom-scrollbar">
            {actionItems.length > 0 && (
              <div className="space-y-0.5">
                <div className="px-2.5 py-1 text-[10px] font-semibold text-text-tertiary uppercase tracking-wider">
                  {tCmd("quickActions")}
                </div>
                {actionItems.map((item) => {
                  const idx = runningIdx++;
                  const isActive = idx === selectedIndex;
                  return (
                    <button
                      type="button"
                      key={item.id}
                      onMouseEnter={() => setSelectedIndex(idx)}
                      onClick={item.onSelect}
                      className={cn(
                        "w-full flex items-center gap-3 px-3 py-2 text-left text-xs sm:text-[13px] rounded-lg transition-colors",
                        isActive
                          ? "bg-surface-active text-text-primary font-medium"
                          : "text-text-secondary hover:bg-surface-hover hover:text-text-primary"
                      )}
                    >
                      <span
                        className={cn(
                          "shrink-0",
                          isActive ? "text-accent-600 dark:text-accent-400" : "text-text-tertiary"
                        )}
                      >
                        {item.icon}
                      </span>
                      <span className="truncate">{item.title}</span>
                      <span className="ml-auto font-mono text-[11px] text-text-tertiary shrink-0">
                        {item.hint}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}

            {navItems.length > 0 && (
              <div className="space-y-0.5">
                <div className="px-2.5 py-1 text-[10px] font-semibold text-text-tertiary uppercase tracking-wider">
                  {tCmd("navigation")}
                </div>
                {navItems.map((item) => {
                  const idx = runningIdx++;
                  const isActive = idx === selectedIndex;
                  return (
                    <button
                      type="button"
                      key={item.id}
                      onMouseEnter={() => setSelectedIndex(idx)}
                      onClick={item.onSelect}
                      className={cn(
                        "w-full flex items-center gap-3 px-3 py-2 text-left text-xs sm:text-[13px] rounded-lg transition-colors",
                        isActive
                          ? "bg-surface-active text-text-primary font-medium"
                          : "text-text-secondary hover:bg-surface-hover hover:text-text-primary"
                      )}
                    >
                      <span
                        className={cn(
                          "shrink-0",
                          isActive ? "text-accent-600 dark:text-accent-400" : "text-text-tertiary"
                        )}
                      >
                        {item.icon}
                      </span>
                      <span className="truncate">{item.title}</span>
                      <span className="ml-auto font-mono text-[11px] text-text-tertiary shrink-0">
                        {item.hint}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        ) : (
          <div className="py-10 px-4 text-center">
            <p className="text-sm text-text-secondary">{tCmd("noResults", { query })}</p>
            <p className="text-xs text-text-tertiary mt-1">{tCmd("noResultsHint")}</p>
          </div>
        )}

        <div className="border-t border-border-subtle px-4 py-2 bg-surface-ground/60 flex items-center justify-between text-[11px] text-text-tertiary">
          <div className="flex items-center gap-3">
            <span className="inline-flex items-center gap-1">
              <kbd className="px-1.5 py-0.5 font-mono bg-surface-card border border-border-subtle rounded text-[10px]">
                ↑↓
              </kbd>
              {tCmd("navigate")}
            </span>
            <span className="inline-flex items-center gap-1">
              <kbd className="px-1.5 py-0.5 font-mono bg-surface-card border border-border-subtle rounded text-[10px]">
                <CornerDownLeft className="w-2.5 h-2.5 inline" />
              </kbd>
              {tCmd("open")}
            </span>
          </div>
          <span className="font-mono text-[10px]">{tCmd("brand")}</span>
        </div>
      </div>
    </div>
  );
}
