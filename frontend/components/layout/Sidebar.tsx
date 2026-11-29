"use client";

import { useEffect, useMemo, useRef, useState, useCallback } from "react";
import { usePathname, Link } from "@/i18n/navigation";
import { useTranslations } from "next-intl";
import {
  ChevronDown,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
  Search,
  Sparkles,
  X,
} from "lucide-react";

import { NAV_GROUPS, isVisible, isPathActive, type NavItem } from "@/lib/navigation";
import { isAdmin, isAnalystOrAdmin, loadAuthState, type User } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { useFocusTrap } from "@/hooks/useFocusTrap";
import { OPEN_COPILOT_EVENT } from "@/components/GlobalSearch";

const SIDEBAR_STORAGE_KEY = "sidebar-collapsed";
const GROUP_COLLAPSE_STORAGE_KEY = "sidebar-collapsed-groups";

interface FloatingTip {
  label: string;
  shortcut?: string;
  top: number;
}

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(SIDEBAR_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

function readCollapsedGroups(): Set<string> {
  try {
    const raw = localStorage.getItem(GROUP_COLLAPSE_STORAGE_KEY);
    if (!raw) return new Set<string>();
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) {
      return new Set<string>(parsed);
    }
  } catch {
    /* 隐私模式下静默降级 */
  }
  return new Set<string>();
}

function saveCollapsedGroups(groups: Set<string>) {
  try {
    const arr = Array.from(groups);
    localStorage.setItem(GROUP_COLLAPSE_STORAGE_KEY, JSON.stringify(arr));
    document.cookie = `sidebar_collapsed_groups=${encodeURIComponent(JSON.stringify(arr))}; path=/; max-age=2592000; SameSite=Lax`;
  } catch {
    /* 隐私模式下静默降级 */
  }
}

/** 折叠状态写回 localStorage + <html> 属性 + cookie，CSS 变量驱动宽度，避免 hydration 抖动。 */
export function setSidebarCollapsed(collapsed: boolean) {
  try {
    localStorage.setItem(SIDEBAR_STORAGE_KEY, String(collapsed));
    document.cookie = `sidebar_collapsed=${collapsed ? "true" : "false"}; path=/; max-age=2592000; SameSite=Lax`;
  } catch {
    /* 隐私模式下 localStorage 不可用时静默降级 */
  }
  document.documentElement.setAttribute("data-sidebar-collapsed", String(collapsed));
}

interface NavContentProps {
  onNavigate?: () => void;
  /** 折叠态下用图标居中布局 */
  collapsed: boolean;
  initialRole?: string | null;
  initialCollapsedGroups?: string[];
  isMounted?: boolean;
  onShowTip?: (tip: FloatingTip | null) => void;
}

function useAuthFlags(initialRole?: string | null) {
  const [role, setRole] = useState<string | null>(initialRole ?? null);
  useEffect(() => {
    const user = loadAuthState()?.user;
    if (user?.role) {
      setRole(user.role);
      document.cookie = `user_role=${encodeURIComponent(user.role)}; path=/; max-age=2592000; SameSite=Lax`;
    } else if (!user) {
      setRole(null);
    }
  }, []);
  const userObj = role ? ({ role } as User) : null;
  return {
    admin: isAdmin(userObj),
    analyst: isAdmin(userObj) || isAnalystOrAdmin(userObj),
  };
}

function SidebarLink({
  item,
  label,
  active,
  collapsed,
  onNavigate,
  onShowTip,
}: {
  item: NavItem;
  label: string;
  active: boolean;
  collapsed: boolean;
  onNavigate?: () => void;
  onShowTip?: (tip: FloatingTip | null) => void;
}) {
  const Icon = item.icon;
  const handleClick = (e: React.MouseEvent<HTMLAnchorElement>) => {
    if (active && (item.path === "/" || item.path === "")) {
      e.preventDefault();
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
    onShowTip?.(null);
    onNavigate?.();
  };

  const triggerTip = (el: HTMLElement) => {
    if (!collapsed || !onShowTip) return;
    const rect = el.getBoundingClientRect();
    onShowTip({
      label: item.badge ? `${label} (${item.badge})` : label,
      top: rect.top + rect.height / 2,
    });
  };

  return (
    <Link
      href={item.path}
      onClick={handleClick}
      onMouseEnter={(e) => triggerTip(e.currentTarget)}
      onMouseLeave={() => collapsed && onShowTip?.(null)}
      onFocus={(e) => triggerTip(e.currentTarget)}
      onBlur={() => collapsed && onShowTip?.(null)}
      aria-current={active ? "page" : undefined}
      aria-label={collapsed ? label : undefined}
      title={collapsed ? undefined : label}
      className={cn(
        "group relative flex items-center gap-2.5 rounded-md text-[13px] transition-colors duration-150",
        collapsed ? "justify-center h-9 w-9 mx-auto" : "h-8 px-2.5",
        active
          ? "bg-surface-active text-text-primary font-medium"
          : "text-text-secondary hover:text-text-primary hover:bg-surface-hover"
      )}
    >
      {active && (
        <span
          aria-hidden="true"
          className={cn(
            "absolute top-1/2 -translate-y-1/2 h-4 w-[2.5px] rounded-full bg-accent-600 dark:bg-accent-400",
            collapsed ? "-left-[11px]" : "left-0"
          )}
        />
      )}
      <Icon
        className={cn(
          "h-4 w-4 shrink-0 transition-colors",
          active
            ? "text-accent-600 dark:text-accent-400"
            : "text-text-tertiary group-hover:text-text-secondary"
        )}
      />
      <span className="sidebar-label truncate whitespace-nowrap flex-1 min-w-0">{label}</span>
      {!collapsed && item.badge && (
        <span className="sidebar-label shrink-0 ml-auto px-1.5 py-0.5 text-[10px] font-mono font-semibold tracking-wider uppercase rounded bg-severity-medium-bg text-severity-medium-fg border border-severity-medium-border leading-none">
          {item.badge}
        </span>
      )}
    </Link>
  );
}

// 跨 NavContent 挂载保留上一次路径（模块级，F5 后自然归零）：
// 首次进入或刷新时视为"无上一次路径"，不自动展开当前分组，
// 从而保留用户手动折叠的偏好；仅 SPA 内真实路由跳转才触发自动展开。
let lastNavPathname: string | null = null;

function NavContent({
  onNavigate,
  collapsed,
  initialRole,
  initialCollapsedGroups = [],
  isMounted = true,
  onShowTip,
}: NavContentProps) {
  const pathname = usePathname();
  const t = useTranslations("navigation");
  const { admin, analyst } = useAuthFlags(initialRole);
  const [collapsedGroups, setCollapsedGroups] = useState<Set<string>>(
    () => new Set(initialCollapsedGroups)
  );

  // 初始化从 localStorage 载入用户折叠偏好
  useEffect(() => {
    const stored = readCollapsedGroups();
    if (stored.size > 0 || initialCollapsedGroups.length > 0) {
      setCollapsedGroups(stored);
    }
  }, []);

  const groups = useMemo(
    () =>
      NAV_GROUPS.map((group) => ({
        ...group,
        label: t(group.key as never),
        items: group.items.filter((item) => isVisible(item, admin, analyst)),
      })).filter((group) => group.items.length > 0),
    [t, admin, analyst]
  );

  // 路由跳转时，自动展开当前活跃页面所在的分组，防止用户在折叠菜单中迷失。
  // 首次挂载（刷新/直达/侧栏重挂载）跳过，避免吞掉用户手动折叠的状态。
  useEffect(() => {
    const prev = lastNavPathname;
    lastNavPathname = pathname;
    if (prev === null || prev === pathname) return;

    const activeGroup = groups.find((g) =>
      g.items.some((item) => isPathActive(pathname, item.path))
    );
    if (activeGroup) {
      setCollapsedGroups((prev) => {
        if (!prev.has(activeGroup.key)) return prev;
        const next = new Set(prev);
        next.delete(activeGroup.key);
        saveCollapsedGroups(next);
        return next;
      });
    }
  }, [pathname, groups]);

  const toggleGroup = (groupKey: string) => {
    setCollapsedGroups((prev) => {
      const next = new Set(prev);
      if (next.has(groupKey)) {
        next.delete(groupKey);
      } else {
        next.add(groupKey);
      }
      saveCollapsedGroups(next);
      return next;
    });
  };

  const navRef = useRef<HTMLElement>(null);
  const [scrollEdges, setScrollEdges] = useState({ top: false, bottom: false });

  const updateScrollEdges = useCallback(() => {
    const el = navRef.current;
    if (!el) return;
    const top = el.scrollTop > 4;
    const bottom = el.scrollTop + el.clientHeight < el.scrollHeight - 4;
    setScrollEdges((prev) => (prev.top === top && prev.bottom === bottom ? prev : { top, bottom }));
  }, []);

  useEffect(() => {
    updateScrollEdges();
    const timer = window.setTimeout(updateScrollEdges, 220);
    const el = navRef.current;
    if (!el || typeof ResizeObserver === "undefined") {
      return () => window.clearTimeout(timer);
    }
    const observer = new ResizeObserver(updateScrollEdges);
    observer.observe(el);
    return () => {
      window.clearTimeout(timer);
      observer.disconnect();
    };
  }, [updateScrollEdges, collapsed, collapsedGroups, groups.length]);

  const handleNavScroll = useCallback(() => {
    if (collapsed) onShowTip?.(null);
    updateScrollEdges();
  }, [collapsed, onShowTip, updateScrollEdges]);

  return (
    <div className="relative flex-1 min-h-0 flex flex-col">
      <div
        aria-hidden="true"
        className={cn(
          "pointer-events-none absolute inset-x-0 top-0 z-10 h-6 bg-gradient-to-b from-surface-card via-surface-card/75 to-transparent transition-opacity duration-200",
          scrollEdges.top ? "opacity-100" : "opacity-0"
        )}
      />
      <nav
        ref={navRef}
        aria-label={t("mainNavigation")}
        onScroll={handleNavScroll}
        className={cn(
          "sidebar-scrollbar flex-1 min-h-0 overflow-y-auto overflow-x-hidden py-3",
          collapsed ? "px-0 space-y-2.5" : "px-2.5 space-y-3.5"
        )}
      >
        {groups.map((group, groupIdx) => {
          const isGroupCollapsed = !collapsed && collapsedGroups.has(group.key);
          const hasActiveItem = group.items.some((item) => isPathActive(pathname, item.path));

          return (
            <div key={group.key}>
              {!collapsed && (
                <button
                  type="button"
                  onClick={() => toggleGroup(group.key)}
                  aria-expanded={!isGroupCollapsed}
                  aria-controls={`sidebar-group-${group.key}`}
                  title={group.label}
                  className="group/btn flex w-full items-center justify-between rounded-md px-2.5 py-1 mb-0.5 transition-colors duration-150 cursor-pointer select-none hover:bg-surface-hover/70"
                >
                  {/* Group headings use typography hierarchy without redundant icons or indent rules */}
                  <span className="flex items-center gap-2 min-w-0">
                    <span
                      className={cn(
                        "sidebar-group-label truncate text-[10px] font-semibold uppercase tracking-[0.08em] transition-colors",
                        hasActiveItem && isGroupCollapsed
                          ? "text-text-primary"
                          : "text-text-tertiary group-hover/btn:text-text-secondary"
                      )}
                    >
                      {group.label}
                    </span>
                    {hasActiveItem && isGroupCollapsed && (
                      <span
                        aria-hidden="true"
                        className="h-1.5 w-1.5 rounded-full bg-accent-600 dark:bg-accent-400 shrink-0"
                      />
                    )}
                  </span>
                  <ChevronDown
                    className={cn(
                      "ml-2 h-3 w-3 shrink-0 text-text-tertiary opacity-70 transition-transform duration-200 group-hover/btn:opacity-100 group-hover/btn:text-text-primary",
                      isGroupCollapsed && "-rotate-90"
                    )}
                    aria-hidden="true"
                  />
                </button>
              )}
              {collapsed && groupIdx > 0 && (
                <div className="mx-auto mb-2.5 h-px w-6 bg-border-subtle" aria-hidden="true" />
              )}
              <div
                id={`sidebar-group-${group.key}`}
                className={cn(
                  "grid",
                  isMounted && "transition-all duration-200 ease-in-out",
                  isGroupCollapsed ? "grid-rows-[0fr] opacity-0" : "grid-rows-[1fr] opacity-100"
                )}
              >
                <div className={cn("overflow-hidden", collapsed ? "space-y-1" : "space-y-0.5")}>
                  {group.items.map((item) => (
                    <SidebarLink
                      key={item.path}
                      item={item}
                      label={t(item.key as never)}
                      active={isPathActive(pathname, item.path)}
                      collapsed={collapsed}
                      onNavigate={onNavigate}
                      onShowTip={onShowTip}
                    />
                  ))}
                </div>
              </div>
            </div>
          );
        })}
      </nav>
      <div
        aria-hidden="true"
        className={cn(
          "pointer-events-none absolute inset-x-0 bottom-0 z-10 h-7 bg-gradient-to-t from-surface-card via-surface-card/80 to-transparent transition-opacity duration-200",
          scrollEdges.bottom ? "opacity-100" : "opacity-0"
        )}
      />
    </div>
  );
}

function SidebarFooter({
  collapsed,
  onShowTip,
}: {
  collapsed: boolean;
  onShowTip?: (tip: FloatingTip | null) => void;
}) {
  const t = useTranslations("navigation");

  const openCommand = () => {
    onShowTip?.(null);
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "k", metaKey: true }));
  };

  const openCopilot = () => {
    onShowTip?.(null);
    window.dispatchEvent(new CustomEvent(OPEN_COPILOT_EVENT));
  };

  const showTip = (el: HTMLElement, label: string, shortcut?: string) => {
    if (!collapsed || !onShowTip) return;
    const rect = el.getBoundingClientRect();
    onShowTip({ label, shortcut, top: rect.top + rect.height / 2 });
  };

  if (collapsed) {
    return (
      <div className="shrink-0 border-t border-border-subtle bg-surface-ground/40 py-2.5 flex flex-col items-center gap-1.5">
        <button
          type="button"
          onClick={openCommand}
          onMouseEnter={(e) => showTip(e.currentTarget, t("quickSearch"), "⌘K")}
          onMouseLeave={() => onShowTip?.(null)}
          onFocus={(e) => showTip(e.currentTarget, t("quickSearch"), "⌘K")}
          onBlur={() => onShowTip?.(null)}
          aria-label={t("quickSearch")}
          className="flex h-8 w-8 items-center justify-center rounded-md text-text-tertiary hover:bg-surface-hover hover:text-text-primary transition-colors cursor-pointer"
        >
          <Search className="h-4 w-4" />
        </button>
        <button
          type="button"
          onClick={openCopilot}
          onMouseEnter={(e) => showTip(e.currentTarget, t("quickCopilot"), "⌘.")}
          onMouseLeave={() => onShowTip?.(null)}
          onFocus={(e) => showTip(e.currentTarget, t("quickCopilot"), "⌘.")}
          onBlur={() => onShowTip?.(null)}
          aria-label={t("quickCopilot")}
          className="flex h-8 w-8 items-center justify-center rounded-md text-ai-fg bg-ai-bg/70 border border-ai-border hover:bg-ai-bg transition-colors cursor-pointer"
        >
          <Sparkles className="h-4 w-4" />
        </button>
      </div>
    );
  }

  return (
    <div className="shrink-0 border-t border-border-subtle bg-surface-ground/40 p-2.5">
      <div className="grid grid-cols-2 gap-1.5">
        <button
          type="button"
          onClick={openCommand}
          className="flex items-center justify-between gap-1.5 px-2 py-1.5 rounded-md border border-border-subtle bg-surface-card hover:bg-surface-hover text-[11px] font-medium text-text-secondary hover:text-text-primary transition-colors cursor-pointer"
        >
          <span className="inline-flex items-center gap-1.5 min-w-0">
            <Search className="h-3 w-3 shrink-0 text-text-tertiary" />
            <span className="truncate whitespace-nowrap">{t("quickSearch")}</span>
          </span>
          <kbd className="font-mono text-[9px] text-text-tertiary shrink-0">⌘K</kbd>
        </button>

        <button
          type="button"
          onClick={openCopilot}
          className="flex items-center justify-between gap-1.5 px-2 py-1.5 rounded-md border border-ai-border bg-ai-bg/80 hover:bg-ai-bg text-[11px] font-medium text-ai-fg transition-colors cursor-pointer"
        >
          <span className="inline-flex items-center gap-1.5 min-w-0">
            <Sparkles className="h-3 w-3 shrink-0" />
            <span className="truncate whitespace-nowrap">Copilot</span>
          </span>
          <kbd className="font-mono text-[9px] opacity-80 shrink-0">⌘.</kbd>
        </button>
      </div>
    </div>
  );
}

function SidebarBrand({
  collapsed,
  onToggle,
  isMounted = true,
  onShowTip,
}: {
  collapsed: boolean;
  onToggle: () => void;
  isMounted?: boolean;
  onShowTip?: (tip: FloatingTip | null) => void;
}) {
  const tCommon = useTranslations("common");
  const collapseTitle = `${tCommon("collapse")} (⌘B)`;
  const expandTitle = `${tCommon("expand")} (⌘B)`;

  return (
    <div
      className={cn(
        "relative flex h-[var(--header-h)] shrink-0 items-center border-b border-border-subtle",
        isMounted && "transition-all duration-200",
        collapsed ? "justify-center px-2" : "justify-between px-3"
      )}
    >
      {collapsed ? (
        // 折叠态：居中品牌按钮，点击展开，Hover 时徽标切换为展开图标并弹出浮动提示
        <button
          type="button"
          onClick={() => {
            onShowTip?.(null);
            onToggle();
          }}
          onMouseEnter={(e) => {
            if (!onShowTip) return;
            const rect = e.currentTarget.getBoundingClientRect();
            onShowTip({
              label: tCommon("expand"),
              shortcut: "⌘B",
              top: rect.top + rect.height / 2,
            });
          }}
          onMouseLeave={() => onShowTip?.(null)}
          aria-expanded={false}
          aria-label={tCommon("expand")}
          className="group relative flex h-9 w-9 items-center justify-center rounded-lg transition-colors hover:bg-surface-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-500/40 cursor-pointer"
        >
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-accent-600 text-white shadow-subtle transition-all duration-150 group-hover:scale-95 group-hover:opacity-0">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <PanelLeftOpen className="absolute h-4 w-4 text-accent-600 dark:text-accent-400 opacity-0 transition-all duration-150 group-hover:opacity-100 group-hover:scale-110" />
        </button>
      ) : (
        // 展开态：左侧品牌 Logo + 标题，右侧放置折叠按钮
        <>
          <Link
            href="/"
            onClick={(e) => {
              if (window.location.pathname === "/zh-CN" || window.location.pathname === "/en") {
                e.preventDefault();
                window.scrollTo({ top: 0, behavior: "smooth" });
              }
            }}
            className="flex items-center gap-2.5 min-w-0 transition-opacity hover:opacity-85"
          >
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-accent-600 text-white shadow-subtle">
              <ShieldCheck className="h-4 w-4" />
            </div>
            <div className="sidebar-label flex flex-col min-w-0">
              <span className="truncate text-sm font-semibold tracking-tight text-text-primary leading-none">
                SOC Copilot
              </span>
              <span className="text-[10px] font-mono font-medium text-text-tertiary tracking-wider uppercase leading-none mt-1">
                SECOPS
              </span>
            </div>
          </Link>

          <button
            type="button"
            onClick={onToggle}
            aria-expanded={true}
            aria-label={tCommon("collapse")}
            title={collapseTitle}
            className="sidebar-label flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-text-muted transition-colors hover:bg-surface-hover hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-500/40 cursor-pointer"
          >
            <PanelLeftClose className="h-4 w-4" />
          </button>
        </>
      )}
    </div>
  );
}

interface SidebarProps {
  initialRole?: string | null;
  initialCollapsed?: boolean;
  initialCollapsedGroups?: string[];
}

/** 桌面端固定侧栏。宽度由 --sidebar-w 驱动，折叠只留图标并配即时浮动 Tooltip。 */
export function Sidebar({
  initialRole = null,
  initialCollapsed = false,
  initialCollapsedGroups = [],
}: SidebarProps) {
  const [collapsed, setCollapsed] = useState(initialCollapsed);
  const [isMounted, setIsMounted] = useState(false);
  const [floatingTip, setFloatingTip] = useState<FloatingTip | null>(null);

  // 首屏由 layout.tsx 的内联脚本设置属性，这里同步一次以对齐按钮图标状态。
  useEffect(() => {
    setIsMounted(true);
    const stored = readCollapsed();
    if (stored !== collapsed) {
      setCollapsed(stored);
    }
  }, []);

  const toggle = useCallback(() => {
    setFloatingTip(null);
    setCollapsed((prev) => {
      const next = !prev;
      setSidebarCollapsed(next);
      return next;
    });
  }, []);

  // 全局快捷键 ⌘B / Ctrl+B 切换侧边栏展开与折叠
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && (e.key === "b" || e.key === "B")) {
        const target = e.target as HTMLElement | null;
        if (
          target?.tagName === "INPUT" ||
          target?.tagName === "TEXTAREA" ||
          target?.isContentEditable
        ) {
          return;
        }
        e.preventDefault();
        toggle();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [toggle]);

  return (
    <>
      <aside
        className={cn(
          "group/sidebar fixed inset-y-0 left-0 z-30 hidden w-[var(--sidebar-w)] overflow-hidden flex-col border-r border-border-subtle bg-surface-card lg:flex",
          isMounted && "transition-[width] duration-150 ease-out"
        )}
        style={{ height: "100dvh" }}
      >
        <SidebarBrand
          collapsed={collapsed}
          onToggle={toggle}
          isMounted={isMounted}
          onShowTip={setFloatingTip}
        />
        <NavContent
          collapsed={collapsed}
          initialRole={initialRole}
          initialCollapsedGroups={initialCollapsedGroups}
          isMounted={isMounted}
          onShowTip={setFloatingTip}
        />
        <SidebarFooter collapsed={collapsed} onShowTip={setFloatingTip} />
      </aside>

      {/* 折叠态专属即时浮动 Tooltip（fixed 定位，不被滚动容器裁切） */}
      {collapsed && floatingTip && (
        <div
          role="tooltip"
          style={{ top: floatingTip.top }}
          className="pointer-events-none fixed left-[72px] z-50 -translate-y-1/2 hidden lg:inline-flex items-center gap-2 rounded-md border border-border-default bg-surface-card px-2.5 py-1.5 text-xs font-medium text-text-primary shadow-md whitespace-nowrap"
        >
          <span>{floatingTip.label}</span>
          {floatingTip.shortcut && (
            <kbd className="font-mono text-[10px] text-text-tertiary px-1 py-0.5 rounded bg-surface-ground border border-border-subtle leading-none">
              {floatingTip.shortcut}
            </kbd>
          )}
        </div>
      )}
    </>
  );
}

interface MobileNavDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  initialRole?: string | null;
  initialCollapsedGroups?: string[];
}

/** 移动端抽屉。与桌面侧栏共用 NAV_GROUPS，不再维护第二份列表。 */
export function MobileNavDrawer({
  isOpen,
  onClose,
  initialRole = null,
  initialCollapsedGroups = [],
}: MobileNavDrawerProps) {
  const drawerRef = useRef<HTMLDivElement>(null);
  useFocusTrap(isOpen, onClose, drawerRef);
  const tCommon = useTranslations("common");

  useEffect(() => {
    if (!isOpen) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
    };
  }, [isOpen]);

  return (
    <>
      <div
        className={cn(
          "fixed inset-0 z-[200] bg-black/50 backdrop-blur-[2px] transition-opacity duration-200",
          isOpen ? "opacity-100" : "pointer-events-none opacity-0"
        )}
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        ref={drawerRef}
        role="dialog"
        aria-modal="true"
        aria-label={tCommon("mainMenu")}
        tabIndex={-1}
        className={cn(
          "group/sidebar fixed inset-y-0 left-0 z-[201] flex w-[260px] max-w-[85vw] flex-col border-r border-border-subtle bg-surface-card transition-transform duration-200 ease-out lg:hidden",
          isOpen ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <div className="flex h-[var(--header-h)] shrink-0 items-center justify-between border-b border-border-subtle px-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-accent-600 text-white">
              <ShieldCheck className="h-4 w-4" />
            </div>
            <span className="text-sm font-semibold tracking-tight text-text-primary">
              SOC Copilot
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={tCommon("close")}
            className="rounded-lg p-2 text-text-tertiary transition-colors hover:bg-surface-hover hover:text-text-primary"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
        <NavContent
          collapsed={false}
          onNavigate={onClose}
          initialRole={initialRole}
          initialCollapsedGroups={initialCollapsedGroups}
          isMounted={true}
        />
      </div>
    </>
  );
}
