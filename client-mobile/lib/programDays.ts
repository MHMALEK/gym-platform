import type { ClientCoachingPlan, ClientWorkoutItem } from "@/lib/api";

export type ProgramDay = {
  index: number;
  title: string;
  notes: string | null;
  items: ClientWorkoutItem[];
};

/** The plan split into its training days. Single-day programs give one day. */
export function programDays(plan: ClientCoachingPlan): ProgramDay[] {
  const items = plan.workout_items ?? [];
  const meta = plan.workout_days ?? [];
  const count = Math.max(meta.length, ...items.map((it) => (it.day_index ?? 0) + 1), 1);
  return Array.from({ length: count }, (_, index) => ({
    index,
    title: meta[index]?.title?.trim() || `Day ${index + 1}`,
    notes: meta[index]?.notes?.trim() || null,
    items: items.filter((it) => (it.day_index ?? 0) === index),
  }));
}

/** The first day with exercises after the one logged last, wrapping round. Days without exercises can't be logged. */
export function nextProgramDay(days: ProgramDay[], lastLogged: number | null): number {
  for (let step = 1; step <= days.length; step += 1) {
    const index = ((lastLogged ?? -1) + step) % days.length;
    if (days[index].items.length > 0) return index;
  }
  return 0;
}
