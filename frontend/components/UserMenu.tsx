"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import {
  ChevronDown,
  ChevronRight,
  LogOut,
  Settings,
  Lock,
  Users,
  ScrollText,
  ShieldCheck,
  ShieldAlert,
  Keyboard,
} from "lucide-react";
import type { User } from "@/lib/types";
import { isAdmin, isAnalystOrAdmin } from "@/lib/auth";
import { cn } from "@/lib/utils";

interface UserMenuProps {
  user: User;
  onLogout: () => void;
  getRoleBadgeClass?: (role: string) => string;
}

export function UserMenu({ user, onLogout, getRoleBadgeClass }: UserMenuProps) {
  const [isOpen, setIsOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const tNav = useTranslations("navigation");
  const tMenu = useTranslations("userMenu");

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setIsOpen(false);
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setIsOpen(false);
      }
    }

    if (isOpen) {
      document.addEventListener("mousedown", handleClickOutside);
      document.addEventListener("keydown", handleKeyDown);
    }
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen]);

  const defaultBadgeClass = useCallback((role: string) => {
    switch (role) {
      case "admin":
        return "bg-ai-bg text-ai-fg border border-ai-border";
      case "analyst":
        return "bg-status-investigating-bg text-status-investigating-fg border border-status-investigating-border";
      case "auditor":
        return "bg-status-active-bg text-status-active-fg border border-status-active-border";
      default:
        return "bg-severity-neutral-bg text-severity-neutral-fg border border-severity-neutral-border";
    }
  }, []);

  const badgeClass = getRoleBadgeClass
    ? getRoleBadgeClass(user.role)
    : defaultBadgeClass(user.role);

  const initial = (user.username || "U").charAt(0).toUpperCase();
  const is2FA = Boolean(user.is_totp_enabled);
  const totpPolicy = user.totp_policy || "sudo";

  const closeMenu = () => setIsOpen(false);

  return (
    <div className="relative shrink-0" ref={menuRef}>
      {/* Navbar trigger button */}
      <button
        type="button"
        data-testid="user-menu"
        onClick={() => setIsOpen(!isOpen)}
        className={cn(
          "h-8 inline-flex items-center gap-2 p-1 pr-2.5 rounded-lg border transition-colors duration-150 select-none shrink-0 whitespace-nowrap focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 cursor-pointer",
          isOpen
            ? "border-accent-500/70 bg-surface-active text-text-primary"
            : "bg-surface-hover border-border-subtle hover:border-border-default text-text-primary"
        )}
        aria-expanded={isOpen}
        aria-haspopup="menu"
        aria-label={tNav("userAccount")}
      >
        {/* Avatar & online dot */}
        <div className="relative shrink-0">
          <div className="w-6 h-6 rounded-md bg-accent-600 text-white font-semibold text-[10px] flex items-center justify-center">
            {initial}
          </div>
          <span
            className="absolute -bottom-0.5 -right-0.5 w-2 h-2 rounded-full bg-status-active ring-1 ring-surface-card"
            title={tNav("online")}
          />
        </div>

        {/* Username */}
        <span className="text-xs font-medium max-w-[5rem] xl:max-w-[7.5rem] truncate leading-none">
          {user.username}
        </span>

        {/* Role tag */}
        <span
          className={cn(
            "px-1.5 py-0.5 rounded font-mono text-[9px] font-semibold uppercase tracking-wider hidden sm:inline-block leading-none",
            badgeClass
          )}
        >
          {user.role}
        </span>

        {/* Caret icon */}
        <ChevronDown
          className={cn(
            "w-3 h-3 text-text-tertiary transition-transform duration-150",
            isOpen && "rotate-180 text-text-primary"
          )}
        />
      </button>

      {/* Precision Ops User Menu Popover */}
      {isOpen && (
        <div
          role="menu"
          className="absolute right-0 top-full mt-2 w-[280px] rounded-xl bg-surface-card border border-border-default shadow-lg p-2 z-50"
        >
          {/* 1. Identity & 2FA Posture Header */}
          <div className="p-2.5 rounded-lg bg-surface-ground border border-border-subtle space-y-2.5">
            <div className="flex items-center gap-2.5">
              <div className="relative shrink-0">
                <div className="w-9 h-9 rounded-lg bg-accent-600 text-white text-sm font-semibold flex items-center justify-center">
                  {initial}
                </div>
                <span
                  className="absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full bg-status-active ring-2 ring-surface-ground"
                  title={tMenu("statusOnline")}
                />
              </div>

              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-1.5">
                  <span className="text-sm font-semibold text-text-primary truncate leading-tight">
                    {user.username}
                  </span>
                  <span
                    className={cn(
                      "px-1.5 py-0.5 rounded font-mono text-[9px] font-semibold uppercase tracking-wider shrink-0 leading-none",
                      badgeClass
                    )}
                  >
                    {user.role}
                  </span>
                </div>
                <div
                  className="text-xs font-mono text-text-tertiary truncate mt-0.5"
                  title={user.email || `${user.username}@soc.local`}
                >
                  {user.email || `${user.username}@soc.local`}
                </div>
              </div>
            </div>

            {/* Account Security Posture Badge */}
            <Link
              href="/settings"
              onClick={closeMenu}
              className={cn(
                "group flex items-center justify-between px-2.5 py-1.5 rounded-md border transition-colors text-xs select-none",
                is2FA
                  ? "bg-status-active-bg border-status-active-border text-status-active-fg"
                  : "bg-status-pending-bg border-status-pending-border text-status-pending-fg"
              )}
            >
              <div className="flex items-center gap-2 min-w-0">
                {is2FA ? (
                  <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
                ) : (
                  <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
                )}
                <span className="font-medium text-xs truncate">
                  {is2FA ? tMenu("twoFaProtected") : tMenu("twoFaInactive")}
                </span>
              </div>
              <span className="font-mono text-[10px] font-semibold shrink-0 flex items-center gap-0.5">
                <span>
                  {is2FA
                    ? totpPolicy === "login"
                      ? tMenu("policyLogin")
                      : tMenu("policySudo")
                    : tMenu("setupTwoFa")}
                </span>
                <ChevronRight className="w-3 h-3 opacity-75 transition-transform group-hover:translate-x-0.5" />
              </span>
            </Link>
          </div>

          {/* 2. Personal */}
          <div className="pt-2 pb-1">
            <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-text-tertiary">
              {tMenu("groupPersonal")}
            </div>
            <div className="space-y-0.5">
              <Link
                href="/settings"
                onClick={closeMenu}
                className="flex items-center justify-between px-2.5 py-1.5 text-xs font-medium text-text-secondary hover:text-text-primary hover:bg-surface-hover rounded-lg transition-colors group cursor-pointer"
              >
                <div className="flex items-center gap-2.5">
                  <Settings className="w-3.5 h-3.5 text-text-tertiary group-hover:text-text-primary transition-colors shrink-0" />
                  <span>{tMenu("preferencesSettings")}</span>
                </div>
                <ChevronRight className="w-3.5 h-3.5 text-text-tertiary opacity-0 group-hover:opacity-100 transition-opacity" />
              </Link>

              <Link
                href="/change-password"
                onClick={closeMenu}
                className="flex items-center justify-between px-2.5 py-1.5 text-xs font-medium text-text-secondary hover:text-text-primary hover:bg-surface-hover rounded-lg transition-colors group cursor-pointer"
              >
                <div className="flex items-center gap-2.5">
                  <Lock className="w-3.5 h-3.5 text-text-tertiary group-hover:text-text-primary transition-colors shrink-0" />
                  <span>{tNav("changePassword")}</span>
                </div>
                <ChevronRight className="w-3.5 h-3.5 text-text-tertiary opacity-0 group-hover:opacity-100 transition-opacity" />
              </Link>
            </div>
          </div>

          {/* 3. Administration */}
          {(isAdmin(user) || isAnalystOrAdmin(user)) && (
            <div className="pt-2 pb-1 border-t border-border-subtle mt-1">
              <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-text-tertiary">
                {tMenu("groupAdmin")}
              </div>
              <div className="space-y-0.5">
                {isAdmin(user) && (
                  <Link
                    href="/admin/users"
                    onClick={closeMenu}
                    className="flex items-center justify-between px-2.5 py-1.5 text-xs font-medium text-text-secondary hover:text-text-primary hover:bg-surface-hover rounded-lg transition-colors group cursor-pointer"
                  >
                    <div className="flex items-center gap-2.5">
                      <Users className="w-3.5 h-3.5 text-text-tertiary group-hover:text-text-primary transition-colors shrink-0" />
                      <span>{tMenu("teamRoles")}</span>
                    </div>
                    <span className="px-1.5 py-0.5 rounded text-[9px] font-mono font-medium bg-ai-bg text-ai-fg border border-ai-border">
                      RBAC
                    </span>
                  </Link>
                )}

                <Link
                  href="/audit"
                  onClick={closeMenu}
                  className="flex items-center justify-between px-2.5 py-1.5 text-xs font-medium text-text-secondary hover:text-text-primary hover:bg-surface-hover rounded-lg transition-colors group cursor-pointer"
                >
                  <div className="flex items-center gap-2.5">
                    <ScrollText className="w-3.5 h-3.5 text-text-tertiary group-hover:text-text-primary transition-colors shrink-0" />
                    <span>{tMenu("auditCompliance")}</span>
                  </div>
                  <ChevronRight className="w-3.5 h-3.5 text-text-tertiary opacity-0 group-hover:opacity-100 transition-opacity" />
                </Link>
              </div>
            </div>
          )}

          <div className="border-t border-border-subtle my-1" />

          {/* 4. Footer Actions */}
          <div className="space-y-0.5 pt-0.5">
            <button
              type="button"
              onClick={() => {
                closeMenu();
                document.dispatchEvent(new KeyboardEvent("keydown", { key: "?" }));
              }}
              className="w-full flex items-center justify-between px-2.5 py-1.5 text-xs font-medium text-text-secondary hover:text-text-primary hover:bg-surface-hover rounded-lg transition-colors group cursor-pointer"
            >
              <div className="flex items-center gap-2.5">
                <Keyboard className="w-3.5 h-3.5 text-text-tertiary group-hover:text-text-primary transition-colors shrink-0" />
                <span>{tMenu("keyboardShortcuts")}</span>
              </div>
              <kbd className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-surface-ground text-text-tertiary border border-border-subtle leading-none">
                ?
              </kbd>
            </button>

            <button
              type="button"
              onClick={() => {
                closeMenu();
                onLogout();
              }}
              className="w-full flex items-center justify-between px-2.5 py-1.5 text-xs font-medium text-status-failed-fg hover:bg-status-failed-bg rounded-lg transition-colors group cursor-pointer"
            >
              <div className="flex items-center gap-2.5">
                <LogOut className="w-3.5 h-3.5 shrink-0 transition-transform group-hover:translate-x-0.5" />
                <span>{tNav("logout")}</span>
              </div>
              <span className="text-[10px] font-mono opacity-0 group-hover:opacity-80 transition-opacity">
                {tMenu("signOut")}
              </span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
