/**
 * Error code mappings for user-friendly error messages (zh-CN default + en fallback)
 */

import { isEnglishLocale } from "./locale";

export interface ErrorCodeMapping {
  title: string;
  message: string;
  suggestion?: string;
  actionLabel?: string;
  action?: () => void;
}

const ERROR_CODES_ZH: Record<number, ErrorCodeMapping> = {
  400: {
    title: "请求参数无效",
    message: "请求无效或无法处理。",
    suggestion: "请检查输入内容后重试；若问题持续存在，请联系系统管理员。",
  },
  401: {
    title: "需要身份认证",
    message: "您需要先登录才能访问此资源。",
    suggestion: "请重新登录后继续操作。",
    actionLabel: "前往登录",
  },
  403: {
    title: "访问被拒绝",
    message: "您没有执行此操作的权限。",
    suggestion: "此操作需要更高权限；如认为有误，请联系您的安全管理员。",
  },
  404: {
    title: "未找到资源",
    message: "未找到请求的资源。",
    suggestion: "该资源可能已被移动或删除，请检查链接后重试。",
  },
  409: {
    title: "请求冲突",
    message: "当前请求与服务器状态存在冲突。",
    suggestion: "请刷新页面后重试；若正在创建资源，该条目可能已存在。",
  },
  422: {
    title: "数据校验失败",
    message: "请求中包含无效的数据字段。",
    suggestion: "请检查表单输入并修正错误项后重试。",
  },
  429: {
    title: "请求过于频繁",
    message: "短时间内发送了过多请求。",
    suggestion: "请稍等片刻后再重试。",
  },
  500: {
    title: "服务器内部错误",
    message: "服务端处理请求时发生异常。",
    suggestion: "请稍后重试；若问题持续，请联系运维团队。",
    actionLabel: "重试",
  },
  502: {
    title: "网关错误",
    message: "上游服务返回了无效响应。",
    suggestion: "通常为临时波动，请稍候片刻再重试。",
    actionLabel: "重试",
  },
  503: {
    title: "服务暂不可用",
    message: "当前服务暂时不可用。",
    suggestion: "系统可能正在维护或重启，请稍后再试。",
  },
  504: {
    title: "网关超时",
    message: "服务器未在规定时间内收到响应。",
    suggestion: "本次请求耗时过长，请稍后重试。",
    actionLabel: "重试",
  },
};

const ERROR_CODES_EN: Record<number, ErrorCodeMapping> = {
  400: {
    title: "Invalid Request",
    message: "The request was invalid or cannot be served.",
    suggestion: "Please check your input and try again. If the problem persists, contact support.",
  },
  401: {
    title: "Authentication Required",
    message: "You need to sign in to access this resource.",
    suggestion: "Please log in to continue.",
    actionLabel: "Go to Login",
  },
  403: {
    title: "Access Denied",
    message: "You do not have permission to perform this action.",
    suggestion:
      "This action requires elevated privileges. Please contact your administrator if you believe this is an error.",
  },
  404: {
    title: "Not Found",
    message: "The requested resource was not found.",
    suggestion: "The resource may have been moved or deleted. Please check the URL and try again.",
  },
  409: {
    title: "Conflict",
    message: "The request conflicts with the current state of the server.",
    suggestion:
      "Please refresh the page and try again. If you are trying to create a resource, it may already exist.",
  },
  422: {
    title: "Validation Error",
    message: "The request contains invalid data.",
    suggestion: "Please check your input fields and correct any errors.",
  },
  429: {
    title: "Too Many Requests",
    message: "You have sent too many requests in a given amount of time.",
    suggestion: "Please wait a moment and try again later.",
  },
  500: {
    title: "Server Error",
    message: "Something went wrong on our end.",
    suggestion: "Our team has been notified. Please try again later.",
    actionLabel: "Retry",
  },
  502: {
    title: "Bad Gateway",
    message: "The server received an invalid response from an upstream server.",
    suggestion: "This is usually a temporary issue. Please wait a moment and try again.",
    actionLabel: "Retry",
  },
  503: {
    title: "Service Unavailable",
    message: "The service is temporarily unavailable.",
    suggestion: "We are performing maintenance. Please try again later.",
  },
  504: {
    title: "Gateway Timeout",
    message: "The server did not receive a timely response.",
    suggestion: "The request took too long to process. Please try again.",
    actionLabel: "Retry",
  },
};

const NETWORK_ERROR_ZH: ErrorCodeMapping = {
  title: "网络连接异常",
  message: "无法连接到服务器。",
  suggestion: "请检查网络连接或后端服务状态后重试。",
  actionLabel: "重试",
};

const NETWORK_ERROR_EN: ErrorCodeMapping = {
  title: "Network Error",
  message: "Unable to connect to the server.",
  suggestion: "Please check your internet connection and try again.",
  actionLabel: "Retry",
};

const TIMEOUT_ERROR_ZH: ErrorCodeMapping = {
  title: "请求超时",
  message: "请求响应时间过长，已自动中断。",
  suggestion: "服务器当前负载可能较高，请稍后重试。",
  actionLabel: "重试",
};

const TIMEOUT_ERROR_EN: ErrorCodeMapping = {
  title: "Request Timeout",
  message: "The request took too long to complete.",
  suggestion: "The server may be experiencing high load. Please try again later.",
  actionLabel: "Retry",
};

const UNKNOWN_ERROR_ZH: ErrorCodeMapping = {
  title: "未知错误",
  message: "发生意外错误。",
  suggestion: "请重试；如问题持续存在，请联系技术支持。",
  actionLabel: "重试",
};

const UNKNOWN_ERROR_EN: ErrorCodeMapping = {
  title: "Unexpected Error",
  message: "An unexpected error occurred.",
  suggestion: "Please try again. If the problem persists, contact support.",
  actionLabel: "Retry",
};

const ENDPOINT_ERRORS_ZH: Record<string, Record<number, ErrorCodeMapping>> = {
  "/api/ai/analyze": {
    500: {
      title: "AI 分析失败",
      message: "AI 分析服务执行过程中发生错误。",
      suggestion: "可能是并发较高或模型接口临时波动，请稍后重试。",
      actionLabel: "重新分析",
    },
    503: {
      title: "AI 服务暂不可用",
      message: "AI 分析服务当前不可用。",
      suggestion: "请检查 AI 模型配置或稍后重试。",
    },
  },
  "/api/playbooks/runs": {
    409: {
      title: "剧本正在运行",
      message: "该编排剧本当前已在运行中。",
      suggestion: "请等待当前执行完成后再发起新任务。",
      actionLabel: "查看状态",
    },
  },
  "/api/threat-intel/query": {
    500: {
      title: "威胁情报查询失败",
      message: "无法查询威胁情报数据源。",
      suggestion: "外部威胁情报源可能暂时不可用，请稍后重试。",
      actionLabel: "重试",
    },
  },
};

const ENDPOINT_ERRORS_EN: Record<string, Record<number, ErrorCodeMapping>> = {
  "/api/ai/analyze": {
    500: {
      title: "AI Analysis Failed",
      message: "The AI analysis service encountered an error.",
      suggestion: "This could be due to high demand or a temporary issue. Please try again.",
      actionLabel: "Retry Analysis",
    },
    503: {
      title: "AI Service Unavailable",
      message: "The AI analysis service is currently unavailable.",
      suggestion: "We are working to restore service. Please try again in a few minutes.",
    },
  },
  "/api/playbooks/runs": {
    409: {
      title: "Playbook Already Running",
      message: "This playbook is already running.",
      suggestion: "Please wait for the current run to complete before starting a new one.",
      actionLabel: "View Status",
    },
  },
  "/api/threat-intel/query": {
    500: {
      title: "Threat Intelligence Query Failed",
      message: "Unable to query threat intelligence databases.",
      suggestion:
        "The threat intelligence service may be temporarily unavailable. Please try again later.",
      actionLabel: "Retry",
    },
  },
};

export const ERROR_CODES: Record<number, ErrorCodeMapping> = ERROR_CODES_ZH;
export const NETWORK_ERROR: ErrorCodeMapping = NETWORK_ERROR_ZH;
export const TIMEOUT_ERROR: ErrorCodeMapping = TIMEOUT_ERROR_ZH;
export const UNKNOWN_ERROR: ErrorCodeMapping = UNKNOWN_ERROR_ZH;
export const ENDPOINT_ERRORS: Record<string, Record<number, ErrorCodeMapping>> = ENDPOINT_ERRORS_ZH;

export function getErrorCodeMapping(status: number): ErrorCodeMapping | undefined {
  return (isEnglishLocale() ? ERROR_CODES_EN : ERROR_CODES_ZH)[status];
}

export function getEndpointErrorMapping(
  endpoint: string | undefined,
  status: number
): ErrorCodeMapping | undefined {
  if (!endpoint) return undefined;
  const table = isEnglishLocale() ? ENDPOINT_ERRORS_EN : ENDPOINT_ERRORS_ZH;
  return table[endpoint]?.[status];
}

export function getNetworkError(): ErrorCodeMapping {
  return isEnglishLocale() ? NETWORK_ERROR_EN : NETWORK_ERROR_ZH;
}

export function getTimeoutError(): ErrorCodeMapping {
  return isEnglishLocale() ? TIMEOUT_ERROR_EN : TIMEOUT_ERROR_ZH;
}

export function getUnknownError(): ErrorCodeMapping {
  return isEnglishLocale() ? UNKNOWN_ERROR_EN : UNKNOWN_ERROR_ZH;
}
