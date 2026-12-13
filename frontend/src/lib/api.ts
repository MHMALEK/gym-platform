import type { HttpError } from "@refinedev/core";

import { accessToken } from "./supabase";

const base = import.meta.env.VITE_API_URL ?? "";

export const apiPrefix = `${base}/api/v1`;

/** Refine reads `statusCode` for notifications; plain `Error` yields "status code: undefined". */
export function httpErrorFromResponse(res: Response, bodyText: string): HttpError {
  const trimmed = bodyText.trim();
  const message = trimmed || res.statusText || `HTTP ${res.status}`;
  return { message, statusCode: res.status };
}

/** FastAPI `{"detail": "..."}` text from an error thrown by httpErrorFromResponse, if any. */
export function apiErrorDetail(error: unknown): string | null {
  const message = (error as { message?: unknown } | null)?.message;
  if (typeof message !== "string") return null;
  try {
    const detail = (JSON.parse(message) as { detail?: unknown }).detail;
    return typeof detail === "string" ? detail : null;
  } catch {
    return null;
  }
}

export function authHeaders(): HeadersInit {
  const t = accessToken();
  const h: Record<string, string> = { "Content-Type": "application/json" };
  if (t) h.Authorization = `Bearer ${t}`;
  return h;
}

/** GET/HEAD requests: no `Content-Type` so intermediaries do not treat the call as JSON. */
export function authBearerHeaders(): HeadersInit {
  const t = accessToken();
  const h: Record<string, string> = {};
  if (t) h.Authorization = `Bearer ${t}`;
  return h;
}

export async function apiBootstrap(): Promise<void> {
  const res = await fetch(`${apiPrefix}/auth/bootstrap`, {
    method: "POST",
    headers: authHeaders(),
  });
  if (!res.ok) throw httpErrorFromResponse(res, await res.text());
}
