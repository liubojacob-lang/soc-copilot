// Authentication utilities (HttpOnly Cookie session flow)
//
// Access tokens are stored in HttpOnly cookies managed by the backend and sent
// automatically via `credentials: "include"`. Legacy localStorage token reads
// and writes have been removed to prevent XSS token exposure.

export function getAccessToken(): string | null {
  return null;
}

export function getAuthHeaders(): Record<string, string> {
  return {};
}

export function setAccessToken(_token: string): void {
  // No-op: session tokens are managed via HttpOnly cookies set by the backend.
}

export function clearAccessToken(): void {
  // Clean up any legacy token key that may remain in localStorage.
  if (typeof window !== "undefined") {
    localStorage.removeItem("access_token");
  }
}
