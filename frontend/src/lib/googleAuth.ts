import { devAuth, getSupabase, requireSupabase } from "./supabase";

/**
 * Where the visitor pressed the button. A Google account that isn't linked to a
 * profile yet may only create one from a sign-up page: otherwise a client who
 * lands on the coach sign-in page would silently become a coach.
 */
export type GoogleIntent = "login" | "signup";

/** On a sign-up page: arrived with a Google account that has no profile here. */
export const GOOGLE_UNLINKED = "unlinked";

let enabled: Promise<boolean> | undefined;

/** Whether the Google provider is switched on in Supabase; the button stays hidden until it is. */
export function isGoogleEnabled(): Promise<boolean> {
  if (devAuth || !getSupabase()) return Promise.resolve(false);
  enabled ??= fetch(`${import.meta.env.VITE_SUPABASE_URL}/auth/v1/settings`, {
    headers: { apikey: import.meta.env.VITE_SUPABASE_ANON_KEY },
  })
    .then(async (res) => res.ok && (await res.json())?.external?.google === true)
    .catch(() => {
      enabled = undefined; // offline or blocked: ask again next time
      return false;
    });
  return enabled;
}

/** Leaves for Google; the visitor comes back to the audience's login page (see useResumeSession). */
export async function continueWithGoogle(options: {
  audience: "coach" | "client";
  intent: GoogleIntent;
  inviteCode?: string;
}): Promise<void> {
  const back = new URL(options.audience === "client" ? "/client/login" : "/login", window.location.origin);
  back.searchParams.set("google", options.intent);
  if (options.inviteCode) back.searchParams.set("invite", options.inviteCode);
  const { error } = await requireSupabase().auth.signInWithOAuth({
    provider: "google",
    // Always show the account picker: gym computers and phones are often shared.
    options: { redirectTo: back.href, queryParams: { prompt: "select_account" } },
  });
  if (error) throw error;
}
