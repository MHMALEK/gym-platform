export function apiBaseUrl(): string {
  const u = process.env.EXPO_PUBLIC_API_URL ?? "";
  return u.replace(/\/$/, "");
}

export function hasApiBaseUrl(): boolean {
  return apiBaseUrl().length > 0;
}

export function apiPrefix(): string {
  return `${apiBaseUrl()}/api/v1`;
}

export function devAuthEnabled(): boolean {
  return process.env.EXPO_PUBLIC_DEV_AUTH === "true";
}

export const DEV_CLIENT_TOKEN = "dev-client";

export function devInviteCode(): string {
  return (process.env.EXPO_PUBLIC_DEV_INVITE_CODE ?? "").trim();
}

/** Same project as the web app (VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY). */
export function supabaseConfig(): { url: string; anonKey: string } | null {
  const url = (process.env.EXPO_PUBLIC_SUPABASE_URL ?? "").trim();
  const anonKey = (process.env.EXPO_PUBLIC_SUPABASE_ANON_KEY ?? "").trim();
  return url && anonKey ? { url, anonKey } : null;
}

/** Web app origin, where the email-confirmation link lands. Production serves it from the API origin. */
export function webAppUrl(): string {
  return (process.env.EXPO_PUBLIC_WEB_URL || apiBaseUrl()).replace(/\/$/, "");
}
