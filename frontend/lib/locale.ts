/**
 * Lightweight active-locale detector for non-React utility modules (error mappers,
 * formatters, API helpers) that cannot call `next-intl` hooks directly.
 *
 * Defaults to Chinese (`zh-CN`), matching `i18n/routing.ts`.
 */
export function isEnglishLocale(): boolean {
  if (typeof window === "undefined") {
    return false;
  }
  const pathname = window.location?.pathname || "";
  if (pathname === "/en" || pathname.startsWith("/en/")) {
    return true;
  }
  if (pathname === "/zh-CN" || pathname.startsWith("/zh-CN/")) {
    return false;
  }
  const docLang = document.documentElement?.lang || "";
  return docLang.toLowerCase().startsWith("en");
}
