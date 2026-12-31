import AsyncStorage from "@react-native-async-storage/async-storage";
import { useFocusEffect } from "expo-router";
import { useCallback, useState } from "react";

import { nextProgramDay, type ProgramDay } from "@/lib/programDays";

const storageKey = (clientId: number) => `client.${clientId}.lastLoggedDay`;

export async function rememberLoggedDay(clientId: number, day: number): Promise<void> {
  try {
    await AsyncStorage.setItem(storageKey(clientId), String(day));
  } catch {
    /* only affects which day is suggested next */
  }
}

async function readLastLoggedDay(clientId: number): Promise<number | null> {
  try {
    const raw = await AsyncStorage.getItem(storageKey(clientId));
    const day = raw == null ? NaN : Number(raw);
    return Number.isInteger(day) && day >= 0 ? day : null;
  } catch {
    return null;
  }
}

/** The day to show first, re-read whenever the screen gains focus. Null until it is known. */
export function useNextProgramDay(clientId: number | undefined, days: ProgramDay[]): number | null {
  const [last, setLast] = useState<number | null | undefined>(undefined);

  useFocusEffect(
    useCallback(() => {
      if (clientId == null) return;
      let cancelled = false;
      void readLastLoggedDay(clientId).then((day) => {
        if (!cancelled) setLast(day);
      });
      return () => {
        cancelled = true;
      };
    }, [clientId]),
  );

  return last === undefined ? null : nextProgramDay(days, last);
}
