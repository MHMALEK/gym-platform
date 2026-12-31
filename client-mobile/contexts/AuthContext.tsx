import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { AppState } from "react-native";

import {
  ApiError,
  apiClientBootstrap,
  apiCoachPreview,
  apiGetClientMe,
  type ClientMe,
} from "../lib/api";
import { DEV_CLIENT_TOKEN, devAuthEnabled, devInviteCode, webAppUrl } from "../lib/config";
import { unregisterPush } from "../lib/push";
import { getSupabase, requireSupabase } from "../lib/supabase";
import { clearDevToken, clearSession, getAccessToken, setDevToken } from "../lib/token";

type AuthContextValue = {
  ready: boolean;
  token: string | null;
  me: ClientMe | null;
  refreshMe: () => Promise<void>;
  signInWithPassword: (email: string, password: string) => Promise<void>;
  signInDev: (inviteCode?: string) => Promise<void>;
  /** Resolves to "confirm-email" when the address must be confirmed before signing in. */
  register: (
    email: string,
    password: string,
    name: string,
    inviteCode: string,
  ) => Promise<"signed-in" | "confirm-email">;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

function metadataString(meta: Record<string, unknown> | undefined, key: string): string | undefined {
  const v = meta?.[key];
  return typeof v === "string" && v.trim() ? v.trim() : undefined;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [token, setToken] = useState<string | null>(null);
  const [me, setMe] = useState<ClientMe | null>(null);

  const refreshMe = useCallback(async () => {
    const t = await getAccessToken();
    if (!t) {
      setMe(null);
      return;
    }
    try {
      setMe(await apiGetClientMe());
    } catch {
      setMe(null);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      let t = await getAccessToken();
      let profile: ClientMe | null = null;
      if (t) {
        try {
          profile = await apiGetClientMe();
        } catch (e) {
          // Only a refusal ends the session; being offline must not sign the user out.
          if (e instanceof ApiError && (e.status === 401 || e.status === 403)) {
            await clearSession();
            t = null;
          }
        }
      }
      if (cancelled) return;
      setToken(t);
      setMe(profile);
      setReady(true);
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const sub = getSupabase()?.auth.onAuthStateChange((event, session) => {
      if (event === "SIGNED_OUT") {
        setToken(null);
        setMe(null);
      } else if (event === "TOKEN_REFRESHED" && session) {
        setToken(session.access_token);
      }
    });
    return () => sub?.data.subscription.unsubscribe();
  }, []);

  // Signed in but the profile didn't load (e.g. started offline): try again when the app is reopened.
  useEffect(() => {
    if (!token || me) return;
    const sub = AppState.addEventListener("change", (state) => {
      if (state === "active") void refreshMe();
    });
    return () => sub.remove();
  }, [token, me, refreshMe]);

  /** Link the signed-in user to their coach; undo the sign-in if the API refuses. */
  const enter = useCallback(async (body: { invite_code?: string; name?: string }) => {
    try {
      await apiClientBootstrap(body);
      const profile = await apiGetClientMe();
      setMe(profile);
      setToken(await getAccessToken());
    } catch (e) {
      await clearSession();
      throw e;
    }
  }, []);

  const signInWithPassword = useCallback(
    async (email: string, password: string) => {
      const { data, error } = await requireSupabase().auth.signInWithPassword({ email: email.trim(), password });
      if (error) throw error;
      await clearDevToken();
      // The first sign-in after confirming the email still has to join the coach; the
      // invite code was kept in the user's metadata at sign-up.
      const meta = data.user.user_metadata;
      await enter({ invite_code: metadataString(meta, "invite_code"), name: metadataString(meta, "full_name") });
    },
    [enter],
  );

  const signInDev = useCallback(async (inviteCode?: string) => {
    await setDevToken(DEV_CLIENT_TOKEN);
    const code = (inviteCode ?? devInviteCode()).trim();
    await apiClientBootstrap(code ? { invite_code: code } : {});
    setToken(DEV_CLIENT_TOKEN);
    setMe(await apiGetClientMe());
  }, []);

  const register = useCallback(
    async (email: string, password: string, name: string, inviteCode: string) => {
      const code = inviteCode.trim();
      if (!code && !devAuthEnabled()) {
        throw new Error("Coach invite code is required.");
      }
      if (devAuthEnabled()) {
        await setDevToken(DEV_CLIENT_TOKEN);
        await apiClientBootstrap({ invite_code: code || undefined, name: name.trim() || undefined });
        setToken(DEV_CLIENT_TOKEN);
        setMe(await apiGetClientMe());
        return "signed-in" as const;
      }
      const sb = requireSupabase();
      // Check the code first: an account created with a wrong code could never join a coach.
      await apiCoachPreview(code);
      const fullName = name.trim();
      const { data, error } = await sb.auth.signUp({
        email: email.trim(),
        password,
        options: {
          emailRedirectTo: `${webAppUrl()}/client/login?confirmed=1`,
          data: { invite_code: code, ...(fullName ? { full_name: fullName } : {}) },
        },
      });
      if (error) throw error;
      if (!data.session) return "confirm-email" as const;
      await enter({ invite_code: code, name: fullName || undefined });
      return "signed-in" as const;
    },
    [enter],
  );

  const signOut = useCallback(async () => {
    await unregisterPush();
    await clearSession();
    setToken(null);
    setMe(null);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      ready,
      token,
      me,
      refreshMe,
      signInWithPassword,
      signInDev,
      register,
      signOut,
    }),
    [ready, token, me, refreshMe, signInWithPassword, signInDev, register, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}

export function useDevAuthAvailable(): boolean {
  return devAuthEnabled();
}
