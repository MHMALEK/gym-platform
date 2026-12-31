import * as SecureStore from "expo-secure-store";

import { devAuthEnabled } from "./config";
import { supabaseAccessToken, supabaseSignOut } from "./supabase";

// Only the dummy dev-login token lives here; supabase-js stores real sessions itself.
const DEV_TOKEN_KEY = "access_token";

async function getDevToken(): Promise<string | null> {
  if (!devAuthEnabled()) return null;
  try {
    return await SecureStore.getItemAsync(DEV_TOKEN_KEY);
  } catch {
    return null;
  }
}

export async function setDevToken(token: string): Promise<void> {
  await SecureStore.setItemAsync(DEV_TOKEN_KEY, token);
}

export async function clearDevToken(): Promise<void> {
  try {
    await SecureStore.deleteItemAsync(DEV_TOKEN_KEY);
  } catch {
    /* ignore */
  }
}

/** Bearer token for API calls: the dev token if dev login is in use, else the live Supabase session. */
export async function getAccessToken(): Promise<string | null> {
  return (await getDevToken()) ?? (await supabaseAccessToken());
}

export async function clearSession(): Promise<void> {
  await clearDevToken();
  try {
    await supabaseSignOut();
  } catch {
    /* the local session is gone either way */
  }
}
