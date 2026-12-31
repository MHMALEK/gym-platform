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

import { ApiError, apiBootstrap, apiGetMe } from "../lib/api";
import { devAuthEnabled } from "../lib/config";
import { unregisterPush } from "../lib/push";
import { getSupabase, requireSupabase } from "../lib/supabase";
import { clearDevToken, clearSession, getAccessToken, setDevToken } from "../lib/token";

type AuthState = {
  ready: boolean;
  token: string | null;
  me: { id: number; name?: string; email?: string | null } | null;
};

type AuthContextValue = AuthState & {
  refreshMe: () => Promise<void>;
  signInWithPassword: (email: string, password: string) => Promise<void>;
  signInDev: () => Promise<void>;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [token, setToken] = useState<string | null>(null);
  const [me, setMe] = useState<AuthState["me"]>(null);

  const refreshMe = useCallback(async () => {
    const t = await getAccessToken();
    if (!t) {
      setMe(null);
      return;
    }
    try {
      const u = await apiGetMe();
      setMe(u);
    } catch {
      setMe(null);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      let t = await getAccessToken();
      let profile: AuthState["me"] = null;
      if (t) {
        try {
          profile = await apiGetMe();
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

  const signInWithPassword = useCallback(async (email: string, password: string) => {
    const { error } = await requireSupabase().auth.signInWithPassword({ email: email.trim(), password });
    if (error) throw error;
    await clearDevToken();
    try {
      await apiBootstrap();
      const profile = await apiGetMe();
      setMe(profile);
      setToken(await getAccessToken());
    } catch (e) {
      // The API refused this account (e.g. a client, or not on the coach allowlist).
      await clearSession();
      throw e;
    }
  }, []);

  const signInDev = useCallback(async () => {
    await setDevToken("dev");
    await apiBootstrap();
    setToken("dev");
    setMe(await apiGetMe());
  }, []);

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
      signOut,
    }),
    [ready, token, me, refreshMe, signInWithPassword, signInDev, signOut],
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
