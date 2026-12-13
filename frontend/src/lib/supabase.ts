import { createClient, type Session, type SupabaseClient } from "@supabase/supabase-js";

/**
 * Supabase Auth client.
 *
 * supabase-js keeps the session in localStorage under SUPABASE_STORAGE_KEY and
 * refreshes it before it expires; accessToken() reads it from there, so API
 * calls always use the current token. "access_token" is a mirror kept for dev
 * auth (dummy tokens) and for simple "is signed in" checks.
 */

export const ACCESS_TOKEN_KEY = "access_token";
const SUPABASE_STORAGE_KEY = "gym-coach-auth";
const USER_ROLE_KEY = "user_role";

export const devAuth = import.meta.env.VITE_DEV_AUTH === "true";

let client: SupabaseClient | null | undefined;

export function getSupabase(): SupabaseClient | null {
  if (client !== undefined) return client;
  const url = import.meta.env.VITE_SUPABASE_URL;
  const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY;
  client =
    url && anonKey
      ? createClient(url, anonKey, {
          auth: {
            persistSession: true,
            autoRefreshToken: true,
            detectSessionInUrl: true,
            storageKey: SUPABASE_STORAGE_KEY,
          },
        })
      : null;
  return client;
}

export function requireSupabase(): SupabaseClient {
  const sb = getSupabase();
  if (!sb) {
    throw new Error("Sign-in is not configured (VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY).");
  }
  return sb;
}

export function storeSession(session: Session | null): void {
  if (session?.access_token) {
    localStorage.setItem(ACCESS_TOKEN_KEY, session.access_token);
  } else {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
  }
}

/** Bearer token for API calls: the live Supabase session, else the mirror (dev auth). */
export function accessToken(): string | null {
  if (!devAuth) {
    try {
      const raw = localStorage.getItem(SUPABASE_STORAGE_KEY);
      const token = raw ? (JSON.parse(raw) as { access_token?: unknown }).access_token : null;
      if (typeof token === "string" && token) return token;
    } catch {
      /* fall back to the mirror */
    }
  }
  return localStorage.getItem(ACCESS_TOKEN_KEY);
}

let refreshing: Promise<boolean> | null = null;

/** Retry API calls once after a 401, with a freshly refreshed session. */
function installAuthRetry(): void {
  const originalFetch = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    const res = await originalFetch(input, init);
    // Request objects can't be replayed safely (their body is consumed); this app passes URLs.
    if (res.status !== 401 || input instanceof Request) return res;
    const url = typeof input === "string" ? input : input.href;
    if (!url.includes("/api/v1/") || url.includes("/api/v1/auth/")) return res;
    refreshing ??= refreshAccessToken().finally(() => {
      refreshing = null;
    });
    if (!(await refreshing)) return res;
    const headers = new Headers(init?.headers);
    headers.set("Authorization", `Bearer ${accessToken()}`);
    return originalFetch(input, { ...init, headers });
  };
}

/** Call once at startup. No-op in dev-auth mode. */
export function keepAccessTokenInSync(): void {
  if (devAuth) return;
  const sb = getSupabase();
  if (!sb) return;
  installAuthRetry();
  sb.auth.onAuthStateChange((event, session) => {
    if (event === "SIGNED_OUT") {
      storeSession(null);
      localStorage.removeItem(USER_ROLE_KEY);
      return;
    }
    if (session) storeSession(session);
  });
}

/**
 * Current session, refreshed by supabase-js if it has expired, and mirrored
 * into localStorage. Returns null when signed out.
 */
export async function currentSession(): Promise<Session | null> {
  if (devAuth) return null;
  const sb = getSupabase();
  if (!sb) return null;
  const { data } = await sb.auth.getSession();
  storeSession(data.session);
  return data.session;
}

/** Force a refresh after the API rejected the token. True if a new token was stored. */
export async function refreshAccessToken(): Promise<boolean> {
  if (devAuth) return false;
  const sb = getSupabase();
  if (!sb) return false;
  const { data, error } = await sb.auth.refreshSession();
  if (error || !data.session) return false;
  storeSession(data.session);
  return true;
}

export function authErrorMessage(error: unknown): string {
  if (error && typeof error === "object" && "message" in error) {
    return String((error as { message: unknown }).message);
  }
  return String(error);
}
