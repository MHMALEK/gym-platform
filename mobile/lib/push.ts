// Same file in mobile/ and client-mobile/; keep them in step.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { isRunningInExpoGo } from "expo";
import Constants from "expo-constants";
import { router, type Href } from "expo-router";
import { useEffect, useRef } from "react";
import { Platform } from "react-native";

import { apiRegisterDevice, apiRemoveDevice } from "./api";

// Expo Go and the web build have no push. Even importing the module logs an error in Expo Go on
// Android, so load it only in real builds.
const Notifications: typeof import("expo-notifications") | null =
  Platform.OS === "web" || isRunningInExpoGo() ? null : require("expo-notifications");

const TOKEN_KEY = "push_token";
const SIGN_OUT_WAIT_MS = 4000;

Notifications?.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: true,
    shouldSetBadge: false,
  }),
});

let registering: Promise<void> = Promise.resolve();

async function register(): Promise<void> {
  // Written to app.json by `eas init`; without it Expo cannot issue a token.
  const projectId: string | undefined = Constants.expoConfig?.extra?.eas?.projectId ?? Constants.easConfig?.projectId;
  if (!Notifications || !projectId) return;
  try {
    if (Platform.OS === "android") {
      // Android 13+ only shows the permission prompt once a channel exists.
      await Notifications.setNotificationChannelAsync("default", {
        name: "Notifications",
        importance: Notifications.AndroidImportance.HIGH,
      });
    }
    let permission = await Notifications.getPermissionsAsync();
    if (!permission.granted && permission.canAskAgain) permission = await Notifications.requestPermissionsAsync();
    if (!permission.granted) return;
    const { data: token } = await Notifications.getExpoPushTokenAsync({ projectId });
    await AsyncStorage.setItem(TOKEN_KEY, token);
    await apiRegisterDevice(token, Platform.OS);
  } catch (e) {
    // The app works without push; the next start tries again.
    console.warn("Push registration failed", e);
  }
}

/** Call before the session is cleared, so the next person on this phone doesn't get this account's messages. */
export async function unregisterPush(): Promise<void> {
  if (!Notifications) return;
  const remove = async () => {
    await registering;
    const token = await AsyncStorage.getItem(TOKEN_KEY);
    if (!token) return;
    await apiRemoveDevice(token);
    await AsyncStorage.removeItem(TOKEN_KEY);
  };
  const timeout = new Promise<never>((_, reject) =>
    setTimeout(() => reject(new Error("timed out")), SIGN_OUT_WAIT_MS),
  );
  try {
    await Promise.race([remove(), timeout]);
  } catch {
    // Server not reachable: stop delivery on the phone itself.
    await Notifications.unregisterForNotificationsAsync().catch(() => {});
  }
}

type NotificationContent = { data?: Record<string, unknown> | null };

function open(content: NotificationContent) {
  const url = content.data?.url;
  // withAnchor puts the list screen under the opened one, so "back" works.
  if (typeof url === "string" && url.startsWith("/")) router.navigate(url as Href, { withAnchor: true });
}

let lastOpened: string | null = null;

/** Registers this phone and opens the right screen when a notification is tapped. */
export function usePushNotifications(signedIn: boolean) {
  useEffect(() => {
    if (!Notifications || !signedIn) return;
    registering = register();

    const onTap = (response: import("expo-notifications").NotificationResponse) => {
      // A tap that starts the app can arrive both ways below.
      const id = response.notification.request.identifier;
      if (id === lastOpened) return;
      lastOpened = id;
      Notifications.clearLastNotificationResponse();
      open(response.notification.request.content);
    };
    const sub = Notifications.addNotificationResponseReceivedListener(onTap);
    const started = Notifications.getLastNotificationResponse();
    if (started) onTap(started);
    return () => sub.remove();
  }, [signedIn]);
}

/** Runs `refresh` when a notification of this kind arrives or is tapped. */
export function usePushRefresh(kind: "message" | "plan", refresh: () => void) {
  const latest = useRef(refresh);
  useEffect(() => {
    latest.current = refresh;
  }, [refresh]);

  useEffect(() => {
    if (!Notifications) return;
    const run = (content: NotificationContent) => {
      if (content.data?.kind === kind) latest.current();
    };
    const subs = [
      Notifications.addNotificationReceivedListener((n) => run(n.request.content)),
      Notifications.addNotificationResponseReceivedListener((r) => run(r.notification.request.content)),
    ];
    return () => subs.forEach((s) => s.remove());
  }, [kind]);
}
