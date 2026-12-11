/**
 * Error handling utilities for user-friendly error messages.
 *
 * Converts technical API errors into localized (zh-CN default / en) messages
 * suitable for display in the UI.
 */

import { isEnglishLocale } from "./locale";

const HTTP_ERROR_MESSAGES_ZH: Record<number, string> = {
  400: "请求参数无效，请检查输入后重试。",
  401: "登录会话已过期，请重新登录。",
  403: "您没有权限执行此操作。",
  404: "未找到请求的资源。",
  409: "该资源已存在或存在状态冲突。",
  422: "提交的数据格式无效，请检查后重试。",
  429: "请求过于频繁，请稍后再试。",
  500: "服务器发生内部错误，请稍后重试。",
  502: "服务暂时不可用，请稍后重试。",
  503: "服务当前不可用，请稍后重试。",
  504: "请求超时，请稍后重试。",
};

const HTTP_ERROR_MESSAGES_EN: Record<number, string> = {
  400: "Invalid request. Please check your input and try again.",
  401: "Your session has expired. Please log in again.",
  403: "You do not have permission to perform this action.",
  404: "The requested resource was not found.",
  409: "This resource already exists or there is a conflict.",
  422: "The data you provided is invalid. Please check and try again.",
  429: "Too many requests. Please wait a moment and try again.",
  500: "A server error occurred. Please try again later.",
  502: "The server is temporarily unavailable. Please try again.",
  503: "The service is currently unavailable. Please try again later.",
  504: "The request timed out. Please try again.",
};

const ERROR_PATTERNS: Array<{ pattern: RegExp; zh: string; en: string }> = [
  {
    pattern: /network|ECONNREFUSED|ENOTFOUND|fetch failed/i,
    zh: "网络连接异常，请检查网络或服务状态。",
    en: "Network error. Please check your internet connection.",
  },
  {
    pattern: /timeout|ETIMEDOUT/i,
    zh: "请求超时，请稍后重试。",
    en: "The request timed out. Please try again.",
  },
  {
    pattern:
      /unauthorized|invalid token|token expired|invalid credentials|incorrect username or password/i,
    zh: "身份认证失效或凭据无效，请重新登录。",
    en: "Your session has expired. Please log in again.",
  },
  {
    pattern:
      /forbidden|not authorized|permission denied|insufficient permissions|admin privileges required/i,
    zh: "您没有权限执行此操作。",
    en: "You do not have permission to perform this action.",
  },
  {
    pattern: /not found|does not exist/i,
    zh: "未找到请求的资源。",
    en: "The requested resource was not found.",
  },
  {
    pattern: /already exists|duplicate|unique constraint/i,
    zh: "该条目已存在，请勿重复创建。",
    en: "This item already exists.",
  },
  {
    pattern: /invalid.*input|validation failed|invalid format/i,
    zh: "输入数据无效，请检查格式后重试。",
    en: "The data you provided is invalid. Please check and try again.",
  },
  {
    pattern: /rate limit|too many requests/i,
    zh: "请求过于频繁，请稍后再试。",
    en: "Too many requests. Please wait a moment and try again.",
  },
  {
    pattern: /server error|internal error/i,
    zh: "服务器发生内部错误，请稍后重试。",
    en: "A server error occurred. Please try again later.",
  },
  {
    pattern: /connection refused|service unavailable/i,
    zh: "服务暂时不可用，请稍后重试。",
    en: "The service is temporarily unavailable. Please try again later.",
  },
];

const BACKEND_DETAIL_EXACT_ZH: Record<string, string> = {
  "internal server error": "服务器内部错误，请稍后重试。",
  "bad request": "请求参数无效，请检查后重试。",
  "invalid request": "请求无效，请检查输入参数。",
  "not found": "未找到请求的资源。",
  "permission denied": "权限不足，无法执行此操作。",
  "access denied": "访问被拒绝，您没有操作权限。",
  "insufficient permissions": "当前账号权限不足。",
  "alert not found": "未找到指定的告警记录。",
  "trigger not found": "未找到指定的触发器。",
  "alert rule not found": "未找到指定的告警规则。",
  "playbook not found": "未找到指定的编排剧本。",
  "playbook definition not found": "未找到指定的剧本定义。",
  "definition not found": "未找到指定的定义。",
  "run not found": "未找到指定的剧本运行记录。",
  "user not found": "未找到指定的用户。",
  "api key not found": "未找到指定的 API 密钥。",
  "rule not found": "未找到指定的规则。",
  "prompt not found": "未找到指定的提示词模板。",
  "blocked ip not found": "未找到指定的封禁 IP 记录。",
  "vulnerability not found": "未找到指定的漏洞记录。",
  "case not found": "未找到指定的事件工单。",
  "incident not found": "未找到指定的安全事件。",
  "approval not found": "未找到指定的审批记录。",
  "approval has expired": "该审批请求已过期。",
  "not your api key": "您无权操作他人的 API 密钥。",
  "stream service is not running": "实时流服务当前未运行。",
  "playbook apply mode requires admin role": "剧本实操执行模式需要管理员权限。",
  "incorrect username or password": "用户名或密码错误。",
  "invalid 2fa verification code.": "双因素认证验证码无效。",
  "invalid 2fa verification code": "双因素认证验证码无效。",
  "2fa verification failed": "双因素认证验证失败。",
  "invalid account password.": "当前账号密码错误。",
  "invalid account password": "当前账号密码错误。",
  "invalid refresh token": "登录凭证已失效，请重新登录。",
  "cannot reuse recent passwords": "不能重复使用近期设置过的密码。",
  "no default model configured": "尚未配置默认 AI 模型。",
  "default model not found": "未找到默认 AI 模型配置。",
  "failed to persist dynamic config override": "保存动态系统配置失败。",
  "failed to reset dynamic config override": "重置动态系统配置失败。",
  "failed to analyze alert. check server logs for details.": "AI 告警分析失败，请查看服务端日志。",
  "failed to process query. check server logs for details.": "AI 查询处理失败，请查看服务端日志。",
  "failed to recommend playbooks. check server logs for details.":
    "剧本推荐失败，请查看服务端日志。",
  "chat error. check server logs for details.": "AI 对话服务异常，请查看服务端日志。",
  "failed to generate report. check server logs for details.": "报告生成失败，请查看服务端日志。",
};

const BACKEND_DETAIL_REGEX_ZH: Array<{
  pattern: RegExp;
  format: (m: RegExpMatchArray) => string;
}> = [
  {
    pattern: /^Too many failed login attempts\. Account locked for (\d+) minutes?\.?$/i,
    format: (m) => `连续登录失败次数过多，账号已锁定 ${m[1]} 分钟。`,
  },
  {
    pattern: /^Approval is not pending \(current status:\s*([^)]+)\)\.?$/i,
    format: (m) => `该审批当前并非待审批状态（当前状态：${m[1]}）。`,
  },
  {
    pattern: /^Invalid environment\. Must be one of:\s*(.+)$/i,
    format: (m) => `环境参数无效，允许值：${m[1]}`,
  },
  {
    pattern: /^Run not found:\s*(.+)$/i,
    format: (m) => `未找到剧本运行记录：${m[1]}`,
  },
  {
    pattern: /^Alert\s+(.+?)\s+not found\.?$/i,
    format: (m) => `未找到告警：${m[1]}`,
  },
  {
    pattern: /^Task\s+(.+?)\s+not found\.?$/i,
    format: (m) => `未找到任务：${m[1]}`,
  },
  {
    pattern: /^History record\s+(.+?)\s+not found\.?$/i,
    format: (m) => `未找到历史记录：${m[1]}`,
  },
  {
    pattern: /^Model\s+(.+?)\s+not found or not enabled\.?$/i,
    format: (m) => `模型 ${m[1]} 不存在或尚未启用。`,
  },
  {
    pattern: /^Secret\s+['"]?([^'"]+)['"]?\s+not found\.?$/i,
    format: (m) => `未找到密钥：${m[1]}`,
  },
  {
    pattern: /^Secret\s+['"]?([^'"]+)['"]?\s+already exists\.?$/i,
    format: (m) => `密钥 ${m[1]} 已存在。`,
  },
  {
    pattern: /^Request timeout after (\d+(?:\.\d+)?)s$/i,
    format: (m) => `请求超时（超过 ${m[1]} 秒未响应），请稍后重试。`,
  },
  {
    pattern: /^Request failed(?: with status)?\s*\(?(\d{3})\)?$/i,
    format: (m) => HTTP_ERROR_MESSAGES_ZH[Number(m[1])] || `请求失败（状态码 ${m[1]}）。`,
  },
  {
    pattern: /^Failed to get dashboard:\s*(.+)$/i,
    format: (m) => `获取看板数据失败：${m[1]}`,
  },
  {
    pattern: /^Failed to get stats:\s*(.+)$/i,
    format: (m) => `获取统计数据失败：${m[1]}`,
  },
  {
    pattern: /^Failed to reset stats:\s*(.+)$/i,
    format: (m) => `重置统计数据失败：${m[1]}`,
  },
  {
    pattern: /^Failed to list models:\s*(.+)$/i,
    format: (m) => `获取模型列表失败：${m[1]}`,
  },
  {
    pattern: /^Scan failed:\s*(.+)$/i,
    format: (m) => `安全扫描失败：${m[1]}`,
  },
];

/**
 * Localize raw backend HTTPException/API error strings for the active UI locale.
 * Preserves English in `/en/*` and preserves messages that already contain CJK.
 */
export function localizeApiError(rawMessage: string, status?: number): string {
  if (!rawMessage) {
    if (status) {
      const table = isEnglishLocale() ? HTTP_ERROR_MESSAGES_EN : HTTP_ERROR_MESSAGES_ZH;
      return (
        table[status] ||
        (isEnglishLocale() ? `Request failed (${status})` : `请求失败（状态码 ${status}）`)
      );
    }
    return isEnglishLocale() ? "Request failed" : "请求失败，请稍后重试。";
  }

  if (isEnglishLocale() || /[\u4e00-\u9fff]/.test(rawMessage)) {
    return rawMessage;
  }

  const trimmed = rawMessage.trim();
  const exact = BACKEND_DETAIL_EXACT_ZH[trimmed.toLowerCase()];
  if (exact) {
    return exact;
  }

  for (const rule of BACKEND_DETAIL_REGEX_ZH) {
    const match = trimmed.match(rule.pattern);
    if (match) {
      return rule.format(match);
    }
  }

  const patternHit = matchErrorPattern(trimmed);
  if (patternHit) {
    return patternHit;
  }

  if (status && status >= 500 && HTTP_ERROR_MESSAGES_ZH[status]) {
    return HTTP_ERROR_MESSAGES_ZH[status];
  }

  return trimmed;
}

/**
 * Convert an error to a user-friendly message.
 */
export function getErrorMessage(error: unknown, fallbackMessage?: string): string {
  const en = isEnglishLocale();
  const resolvedFallback =
    fallbackMessage ??
    (en ? "An unexpected error occurred. Please try again." : "发生未知错误，请稍后重试。");

  if (!error) {
    return resolvedFallback;
  }

  if (typeof error === "string") {
    return matchErrorPattern(error) || error;
  }

  if (error instanceof Error) {
    const apiError = error as ApiError;
    if (apiError.status) {
      const httpMessage = (en ? HTTP_ERROR_MESSAGES_EN : HTTP_ERROR_MESSAGES_ZH)[apiError.status];
      if (httpMessage) {
        return httpMessage;
      }
    }

    const patternMessage = matchErrorPattern(error.message);
    if (patternMessage) {
      return patternMessage;
    }

    if (error.message && !isTechnicalError(error.message)) {
      return error.message;
    }
  }

  if (typeof error === "object" && error !== null) {
    const errorObj = error as Record<string, unknown>;

    if (typeof errorObj.detail === "string") {
      const patternMessage = matchErrorPattern(errorObj.detail);
      return patternMessage || errorObj.detail;
    }

    if (typeof errorObj.message === "string") {
      const patternMessage = matchErrorPattern(errorObj.message);
      return patternMessage || errorObj.message;
    }

    if (typeof errorObj.error === "string") {
      const patternMessage = matchErrorPattern(errorObj.error);
      return patternMessage || errorObj.error;
    }
  }

  return resolvedFallback;
}

function matchErrorPattern(message: string): string | null {
  const en = isEnglishLocale();
  for (const { pattern, zh, en: enMsg } of ERROR_PATTERNS) {
    if (pattern.test(message)) {
      return en ? enMsg : zh;
    }
  }
  return null;
}

function isTechnicalError(message: string): boolean {
  const technicalPatterns = [
    /Error:/,
    /at \w+\.\w+/,
    /at \w+ \(/,
    /\.\.\.\d+ more/,
    /stack trace/i,
    /exception/i,
    /TypeError:/,
    /ReferenceError:/,
    /SyntaxError:/,
  ];

  return technicalPatterns.some((pattern) => pattern.test(message));
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function isAuthError(error: unknown): boolean {
  if (error instanceof ApiError) {
    return error.status === 401;
  }

  if (error instanceof Error) {
    return /unauthorized|invalid token|token expired|session expired/i.test(error.message);
  }

  return false;
}

export function isNetworkError(error: unknown): boolean {
  if (error instanceof Error) {
    return /network|ECONNREFUSED|ENOTFOUND|fetch failed|connection refused/i.test(error.message);
  }
  return false;
}

export function isTimeoutError(error: unknown): boolean {
  if (error instanceof Error) {
    return /timeout|ETIMEDOUT|aborterror/i.test(error.message);
  }
  return false;
}

export function logError(error: unknown, context?: string): void {
  const message = getErrorMessage(error);
  const timestamp = new Date().toISOString();

  console.error(`[${timestamp}]${context ? ` [${context}]` : ""} ${message}`, error);

  if (typeof window !== "undefined") {
    import("@/lib/sentry")
      .then(({ captureException }) => {
        captureException(error, { context });
      })
      .catch(() => {
        // Ignore Sentry errors
      });
  }
}

export function createErrorHandler(context: string) {
  return (error: unknown): string => {
    logError(error, context);
    return getErrorMessage(error);
  };
}
