import AsyncStorage from "@react-native-async-storage/async-storage";
import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { AppState, Platform } from "react-native";

import { supabaseConfig } from "./config";

const STORAGE_KEY = "gym-coach-auth";

let client: SupabaseClient | null | undefined;

/** Supabase Auth client, or null when EXPO_PUBLIC_SUPABASE_* is not set (dev login only). */
export function getSupabase(): SupabaseClient | null {
  if (client !== undefined) return client;
  const config = supabaseConfig();
  if (!config) return (client = null);
  const sb = createClient(config.url, config.anonKey, {
    auth: {
      storage: AsyncStorage,
      storageKey: STORAGE_KEY,
      persistSession: true,
      autoRefreshToken: true,
      detectSessionInUrl: false,
    },
  });
  // Timers don't run reliably in the background on native, so refresh only while the app is open.
  if (Platform.OS !== "web") {
    AppState.addEventListener("change", (state) => {
      if (state === "active") void sb.auth.startAutoRefresh();
      else void sb.auth.stopAutoRefresh();
    });
  }
  return (client = sb);
}

export function requireSupabase(): SupabaseClient {
  const sb = getSupabase();
  if (!sb) {
    throw new Error("Sign-in is not configured (set EXPO_PUBLIC_SUPABASE_URL and EXPO_PUBLIC_SUPABASE_ANON_KEY).");
  }
  return sb;
}

/** Current access token, refreshed first if it has expired. */
export async function supabaseAccessToken(): Promise<string | null> {
  const sb = getSupabase();
  if (!sb) return null;
  const { data } = await sb.auth.getSession();
  return data.session?.access_token ?? null;
}

/** Sign out on this device only; works offline too. */
export async function supabaseSignOut(): Promise<void> {
  const sb = getSupabase();
  if (!sb) return;
  try {
    await sb.auth.signOut({ scope: "local" });
  } finally {
    // signOut keeps the stored session when it can't reach the server.
    await AsyncStorage.removeItem(STORAGE_KEY);
  }
}
