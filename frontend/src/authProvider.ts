import type { AuthProvider } from "@refinedev/core";

import { apiBootstrap, apiWhoami, clearUserRole, getUserRole, setUserRole } from "./lib/authApi";
import { apiErrorDetail, apiPrefix, authHeaders } from "./lib/api";
import {
  ACCESS_TOKEN_KEY,
  authErrorMessage,
  currentSession,
  devAuth,
  refreshAccessToken,
  requireSupabase,
  storeSession,
} from "./lib/supabase";

const fail = (name: string, error: unknown) => ({
  success: false as const,
  error: { name, message: apiErrorDetail(error) ?? authErrorMessage(error) },
});

/** Create or load the coach profile; sign out again if the API refuses (e.g. a client account). */
async function bootstrapCoach() {
  try {
    await apiBootstrap();
    setUserRole("coach");
    return { success: true as const, redirectTo: "/desk" };
  } catch (e) {
    if (!devAuth) await requireSupabase().auth.signOut();
    storeSession(null);
    clearUserRole();
    return fail("Sign-in refused", e);
  }
}

export const authProvider: AuthProvider = {
  login: async ({ email, password, resume }) => {
    if (devAuth) {
      localStorage.setItem(ACCESS_TOKEN_KEY, "dev");
      return bootstrapCoach();
    }
    try {
      if (resume) {
        // Arrived from the email-confirmation link or Google: the session is already in the URL.
        if (!(await currentSession())) return fail("Sign-in failed", new Error("Please sign in."));
        return bootstrapCoach();
      }
      const { data, error } = await requireSupabase().auth.signInWithPassword({
        email: String(email),
        password: String(password),
      });
      if (error) return fail("Sign-in failed", error);
      storeSession(data.session);
      return bootstrapCoach();
    } catch (e) {
      return fail("Sign-in failed", e);
    }
  },
  register: async ({ email, password, name }) => {
    if (devAuth) {
      localStorage.setItem(ACCESS_TOKEN_KEY, "dev");
      return bootstrapCoach();
    }
    try {
      const fullName = typeof name === "string" ? name.trim() : "";
      const { data, error } = await requireSupabase().auth.signUp({
        email: String(email),
        password: String(password),
        options: {
          emailRedirectTo: `${window.location.origin}/login?confirmed=1`,
          data: fullName ? { full_name: fullName } : {},
        },
      });
      if (error) return fail("Sign-up failed", error);
      if (!data.session) {
        return {
          success: true,
          redirectTo: "/login?check=1",
          successNotification: {
            message: "Check your email",
            description: "Confirm your email address, then sign in.",
          },
        };
      }
      storeSession(data.session);
      return bootstrapCoach();
    } catch (e) {
      return fail("Sign-up failed", e);
    }
  },
  forgotPassword: async ({ email }) => {
    try {
      const { error } = await requireSupabase().auth.resetPasswordForEmail(String(email), {
        redirectTo: `${window.location.origin}/reset-password`,
      });
      if (error) return fail("Could not send reset email", error);
      return {
        success: true,
        successNotification: {
          message: "Check your email",
          description: "If an account exists for that address, a reset link is on its way.",
        },
      };
    } catch (e) {
      return fail("Could not send reset email", e);
    }
  },
  updatePassword: async ({ password }) => {
    try {
      const { error } = await requireSupabase().auth.updateUser({ password: String(password) });
      if (error) return fail("Could not update password", error);
      await currentSession();
      return {
        success: true,
        redirectTo: "/desk",
        successNotification: { message: "Password updated" },
      };
    } catch (e) {
      return fail("Could not update password", e);
    }
  },
  logout: async () => {
    if (!devAuth) {
      try {
        await requireSupabase().auth.signOut();
      } catch {
        /* already signed out */
      }
    }
    storeSession(null);
    clearUserRole();
    return { success: true, redirectTo: "/login" };
  },
  check: async () => {
    if (!devAuth && !(await currentSession())) {
      return { authenticated: false, redirectTo: "/login", logout: true };
    }
    if (!localStorage.getItem(ACCESS_TOKEN_KEY)) {
      return { authenticated: false, redirectTo: "/login", logout: true };
    }
    const role = getUserRole();
    if (role === "client") {
      return { authenticated: false, redirectTo: "/client/login", logout: true };
    }
    if (!role) {
      try {
        const who = await apiWhoami();
        if (who.role === "client") {
          return { authenticated: false, redirectTo: "/client/login", logout: true };
        }
        if (who.role !== "coach") {
          // Signed in but not linked to a coach profile yet (e.g. mid sign-up): stay on the sign-in page.
          return { authenticated: false, redirectTo: "/login" };
        }
        setUserRole("coach");
      } catch {
        /* allow coach routes to surface API errors */
      }
    }
    return { authenticated: true };
  },
  getPermissions: async () => null,
  getIdentity: async () => {
    const res = await fetch(`${apiPrefix}/me`, { headers: authHeaders() });
    if (!res.ok) return null;
    const u = await res.json();
    return {
      id: u.id,
      name: u.name,
      email: u.email,
      avatar: u.logo_url ?? undefined,
    };
  },
  onError: async (error) => {
    const status = (error as { statusCode?: number } | undefined)?.statusCode;
    if (status !== 401) return {};
    if (await refreshAccessToken()) return {};
    return { logout: true, redirectTo: "/login" };
  },
};
