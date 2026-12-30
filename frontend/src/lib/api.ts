const ENV_API_BASE = (import.meta as unknown as { env?: { VITE_API_BASE_URL?: string; PROD?: boolean } }).env;

const IS_LOCAL_DEV =
  !ENV_API_BASE?.PROD &&
  typeof window !== "undefined" &&
  (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1");

const API_BASE = ENV_API_BASE?.VITE_API_BASE_URL || (IS_LOCAL_DEV ? "http://127.0.0.1:8000/api/v1" : "/api/v1");

export function getApiBase(): string {
  return API_BASE;
}

export function getToken(): string | null {
  return localStorage.getItem("fv_token");
}

export function setToken(token: string | null): void {
  if (token) localStorage.setItem("fv_token", token);
  else localStorage.removeItem("fv_token");
}

export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      detail = body.detail || body.message || detail;
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export function resolveMediaUrl(url: string | null | undefined): string | undefined {
  if (!url) return undefined;
  if (url.startsWith("http://") || url.startsWith("https://") || url.startsWith("data:")) {
    return url;
  }
  // Convert relative /api/v1/media/... to full backend origin
  const origin = API_BASE.replace(/\/api\/v1\/?$/, "");
  return `${origin}${url.startsWith("/") ? url : `/${url}`}`;
}

export function formatINR(amount: number | null | undefined): string {
  if (amount === null || amount === undefined) return "Price unavailable";
  return `₹${Math.round(amount).toLocaleString("en-IN")}`;
}
