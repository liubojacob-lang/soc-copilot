// Base API client with common utilities
import { getAuthHeaders } from "./auth";
import { handleUnauthorized, isAuthPath, refreshAccessToken } from "../auth";
import { addCSRFToken, ensureCSRFToken } from "../csrf";
import { localizeApiError } from "../errors";

const CSRF_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

let refreshPromise: Promise<boolean> | null = null;

/**
 * Refresh the session via the refresh_token HttpOnly cookie; concurrent 401
 * handlers share the same in-flight attempt instead of racing the endpoint.
 */
function refreshSession(): Promise<boolean> {
  if (!refreshPromise) {
    const attempt = (async () => {
      try {
        const state = await refreshAccessToken(null);
        return state.isAuthenticated;
      } catch {
        return false;
      }
    })();
    refreshPromise = attempt;
    void attempt.finally(() => {
      if (refreshPromise === attempt) {
        refreshPromise = null;
      }
    });
  }
  return refreshPromise;
}

export type QueryParams = Record<string, string | number | boolean | null | undefined>;

export interface ApiRequestOptions extends RequestInit {
  params?: QueryParams;
}

function appendQueryParams(path: string, params?: QueryParams): string {
  if (!params) return path;
  const searchParams = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null) {
      searchParams.append(key, String(value));
    }
  }
  const queryString = searchParams.toString();
  if (!queryString) return path;
  return path.includes("?") ? `${path}&${queryString}` : `${path}?${queryString}`;
}

class ApiClient {
  private baseUrl: string;

  constructor(baseUrl: string = "") {
    this.baseUrl = baseUrl;
  }

  async request<T>(
    path: string,
    options: ApiRequestOptions = {},
    timeoutMs: number = 30000,
    isRetry: boolean = false
  ): Promise<T> {
    const { params, ...fetchOptions } = options;
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), timeoutMs);
    const method = (fetchOptions.method || "GET").toUpperCase();

    // Cookie flow: make sure a CSRF raw token exists before state-changing
    // requests (double-submit: raw token in header, hash in cookie).
    if (CSRF_METHODS.has(method) && !isAuthPath(path)) {
      await ensureCSRFToken();
    }

    try {
      const pathWithParams = appendQueryParams(path, params);
      const urlWithBust = pathWithParams.includes("?")
        ? `${this.baseUrl}${pathWithParams}&_t=${Date.now()}`
        : `${this.baseUrl}${pathWithParams}?_t=${Date.now()}`;

      const optionsWithCSRF = addCSRFToken(fetchOptions);
      const response = await fetch(urlWithBust, {
        ...optionsWithCSRF,
        signal: controller.signal,
        credentials: "include",
        headers: {
          ...getAuthHeaders(),
          ...(optionsWithCSRF.headers as Record<string, string> | undefined),
        },
      });

      clearTimeout(timeoutId);

      if (response.status === 401 && !isAuthPath(path) && !isRetry) {
        const refreshed = await refreshSession();
        if (refreshed) {
          // Retry once with the fresh session cookie.
          return this.request<T>(path, options, timeoutMs, true);
        }
        // Session is unrecoverable: clear state and send the user to login.
        handleUnauthorized();
      }

      if (!response.ok) {
        let errorMessage = `Request failed with status ${response.status}`;
        let errorData: unknown = undefined;
        try {
          const text = await response.text();
          if (text) {
            try {
              const parsed = JSON.parse(text);
              errorData = parsed;
              if (typeof parsed === "string") {
                errorMessage = parsed;
              } else if (parsed && typeof parsed === "object") {
                const msg =
                  (parsed as Record<string, any>).detail ||
                  (parsed as Record<string, any>).message ||
                  (parsed as Record<string, any>).error ||
                  (parsed as Record<string, any>).title;
                if (typeof msg === "string" && msg.trim()) {
                  errorMessage = msg;
                } else if (Array.isArray((parsed as Record<string, any>).detail)) {
                  errorMessage = (parsed as Record<string, any>).detail
                    .map((d: any) =>
                      typeof d === "object" ? d.msg || JSON.stringify(d) : String(d)
                    )
                    .join("; ");
                } else {
                  errorMessage = text;
                }
              }
            } catch {
              errorMessage = text;
            }
          }
        } catch {
          // ignore stream read error
        }
        throw new ApiError(
          response.status,
          localizeApiError(errorMessage, response.status),
          errorData
        );
      }

      if (response.status === 204) {
        return undefined as unknown as T;
      }

      return response.json();
    } catch (error) {
      clearTimeout(timeoutId);
      if (error instanceof Error && error.name === "AbortError") {
        throw new Error(localizeApiError(`Request timeout after ${timeoutMs / 1000}s`, 504));
      }
      throw error;
    }
  }

  async get<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
    return this.request<T>(path, {
      method: "GET",
      ...options,
    });
  }

  async post<T>(path: string, data: unknown = {}, timeoutMs?: number): Promise<T> {
    return this.request<T>(
      path,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(data),
      },
      timeoutMs
    );
  }

  async put<T>(path: string, data: unknown = {}): Promise<T> {
    return this.request<T>(path, {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(data),
    });
  }

  async patch<T>(path: string, data: unknown = {}): Promise<T> {
    return this.request<T>(path, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(data),
    });
  }

  async delete<T>(path: string): Promise<T> {
    return this.request<T>(path, {
      method: "DELETE",
    });
  }
}

/**
 * Generic API envelope used by import/batch endpoints.
 */
export interface APIResponse<T> {
  success?: boolean;
  status?: string;
  message?: string;
  data: T;
}

export class ApiError extends Error {
  public data?: unknown;

  constructor(
    public status: number,
    message: string,
    data?: unknown
  ) {
    super(message);
    this.name = "ApiError";
    this.data = data;
    Object.setPrototypeOf(this, ApiError.prototype);
  }
}

export const apiClient = new ApiClient("");
