import type { AuthProvider } from "@refinedev/core";

import { apiClientBootstrap, clearUserRole, DEV_CLIENT_TOKEN, setUserRole } from "./lib/authApi";
import { registerPath } from "./components/coachSite/siteLinks";
import i18n from "./i18n";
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

/** Refusals from /auth/client/bootstrap that a client can act on, in their language. */
const REFUSED: Record<number, string> = {
  400: "clientAuth.notLinked",
  403: "clientAuth.isCoach",
  404: "clientAuth.invalidInvite",
};

/**
 * Link the signed-in user to their coach. The invite code is only needed the
 * first time; it is kept in the user's metadata at sign-up so it survives the
 * email-confirmation round trip.
 */
async function bootstrapClient(body: { invite_code?: string; name?: string }) {
  try {
    await apiClientBootstrap(body);
    setUserRole("client");
    return { success: true as const, redirectTo: "/client" };
  } catch (e) {
    const status = (e as { statusCode?: number } | null)?.statusCode ?? 0;
    if (status === 409 && body.invite_code) {
      // A working account, but the personal invite is for another profile: SignedInInvitePage explains.
      setUserRole("client");
      return { success: true as const, redirectTo: registerPath(body.invite_code) };
    }
    if (!devAuth) await requireSupabase().auth.signOut();
    storeSession(null);
    clearUserRole();
    const key = REFUSED[status];
    return fail("Sign-in refused", key ? new Error(i18n.t(key)) : e);
  }
}

function metadataString(meta: Record<string, unknown> | undefined, key: string): string | undefined {
  const v = meta?.[key];
  return typeof v === "string" && v.trim() ? v.trim() : undefined;
}

/** The invite link just opened wins over the code remembered from sign-up. */
function inviteFrom(fromUrl: unknown, meta: Record<string, unknown> | undefined): string | undefined {
  return (typeof fromUrl === "string" && fromUrl.trim()) || metadataString(meta, "invite_code");
}

export const clientAuthProvider: AuthProvider = {
  login: async ({ email, password, invite_code: inviteCode, resume }) => {
    if (devAuth) {
      localStorage.setItem(ACCESS_TOKEN_KEY, DEV_CLIENT_TOKEN);
      return bootstrapClient({ invite_code: typeof inviteCode === "string" ? inviteCode : undefined });
    }
    try {
      if (resume) {
        // Arrived from the email-confirmation link or Google: the session is already in the URL.
        const session = await currentSession();
        if (!session) return fail("Sign-in failed", new Error("Please sign in."));
        const meta = session.user?.user_metadata;
        return bootstrapClient({
          invite_code: inviteFrom(inviteCode, meta),
          name: metadataString(meta, "full_name"),
        });
      }
      const { data, error } = await requireSupabase().auth.signInWithPassword({
        email: String(email),
        password: String(password),
      });
      if (error) return fail("Sign-in failed", error);
      storeSession(data.session);
      const meta = data.user?.user_metadata;
      return bootstrapClient({
        invite_code: inviteFrom(inviteCode, meta),
        name: metadataString(meta, "full_name"),
      });
    } catch (e) {
      return fail("Sign-in failed", e);
    }
  },
  register: async ({ email, password, name, invite_code: inviteCode }) => {
    const code = String(inviteCode ?? "").trim();
    const fullName = typeof name === "string" ? name.trim() : "";
    if (devAuth) {
      localStorage.setItem(ACCESS_TOKEN_KEY, DEV_CLIENT_TOKEN);
      return bootstrapClient({ invite_code: code || undefined, name: fullName || undefined });
    }
    if (!code) {
      return { success: false, error: { name: "Invite", message: "Coach invite code is required" } };
    }
    try {
      const { data, error } = await requireSupabase().auth.signUp({
        email: String(email),
        password: String(password),
        options: {
          emailRedirectTo: `${window.location.origin}/client/login?confirmed=1`,
          data: { invite_code: code, ...(fullName ? { full_name: fullName } : {}) },
        },
      });
      if (error) return fail("Sign-up failed", error);
      if (!data.session) {
        return {
          success: true,
          redirectTo: "/client/login?check=1",
          successNotification: {
            message: "Check your email",
            description: "Confirm your email address, then sign in to join your coach.",
          },
        };
      }
      storeSession(data.session);
      return bootstrapClient({ invite_code: code, name: fullName || undefined });
    } catch (e) {
      return fail("Sign-up failed", e);
    }
  },
  forgotPassword: async ({ email }) => {
    try {
      const { error } = await requireSupabase().auth.resetPasswordForEmail(String(email), {
        redirectTo: `${window.location.origin}/client/reset-password`,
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
        redirectTo: "/client",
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
    return { success: true, redirectTo: "/client/login" };
  },
  check: async () => {
    if (!devAuth && !(await currentSession())) {
      return { authenticated: false, redirectTo: "/client/login", logout: true };
    }
    if (!localStorage.getItem(ACCESS_TOKEN_KEY)) {
      return { authenticated: false, redirectTo: "/client/login", logout: true };
    }
    if (localStorage.getItem("user_role") === "coach") {
      return { authenticated: false, redirectTo: "/login", logout: true };
    }
    const res = await fetch(`${apiPrefix}/client/me`, { headers: authHeaders() });
    if (!res.ok) {
      return { authenticated: false, redirectTo: "/client/login", logout: true };
    }
    return { authenticated: true };
  },
  getPermissions: async () => null,
  getIdentity: async () => {
    const res = await fetch(`${apiPrefix}/client/me`, { headers: authHeaders() });
    if (!res.ok) return null;
    const u = await res.json();
    return { id: u.id, name: u.name, email: u.email ?? undefined };
  },
  onError: async (error) => {
    const status = (error as { statusCode?: number } | undefined)?.statusCode;
    if (status !== 401) return {};
    if (await refreshAccessToken()) return {};
    return { logout: true, redirectTo: "/client/login" };
  },
};
