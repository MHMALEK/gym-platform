import type { ClientWorkoutItem } from "@/lib/api";

export type WorkoutSetLog = {
  set_number: number;
  reps: number | null;
  weight_kg: number | null;
  completed: boolean;
};

export type WorkoutEntryLog = {
  exercise_id: number | null;
  exercise_name: string;
  sort_order: number;
  prescribed_sets: number | null;
  prescribed_reps: number | null;
  sets: WorkoutSetLog[];
  completed: boolean;
  notes: string | null;
};

export type ClientWorkoutSession = {
  id: number;
  started_at: string;
  completed_at: string | null;
  notes: string | null;
  title?: string | null;
  entries: WorkoutEntryLog[];
  exercise_count: number;
  completed_exercise_count: number;
  created_at: string;
};

type PlanExercise = { head: ClientWorkoutItem; setRows: ClientWorkoutItem[] };

/** One group per exercise. Newer plans store an exercise row followed by one row per set. */
export function groupPlanItems(items: ClientWorkoutItem[]): PlanExercise[] {
  const groups: PlanExercise[] = [];
  for (const item of items) {
    const last = groups[groups.length - 1];
    if (
      item.row_type === "set" &&
      last &&
      (!item.exercise_instance_id || item.exercise_instance_id === last.head.exercise_instance_id)
    ) {
      last.setRows.push(item);
    } else {
      groups.push({ head: item, setRows: [] });
    }
  }
  return groups;
}

export function buildEntriesFromPlanItems(items: ClientWorkoutItem[]): WorkoutEntryLog[] {
  return groupPlanItems(items).map(({ head: item, setRows }, idx) => {
    const prescribed_sets = setRows.length || (item.sets ?? null);
    const prescribed_reps = setRows[0]?.reps ?? item.reps ?? null;
    const sets = Array.from({ length: Math.max(prescribed_sets ?? 1, 1) }, (_, i): WorkoutSetLog => ({
      set_number: i + 1,
      reps: setRows[i]?.reps ?? item.reps ?? null,
      weight_kg: setRows[i]?.weight_kg ?? item.weight_kg ?? null,
      completed: false,
    }));
    return {
      exercise_id: item.exercise_id,
      exercise_name: item.exercise_name ?? `Exercise #${item.exercise_id}`,
      sort_order: idx,
      prescribed_sets,
      prescribed_reps,
      sets,
      completed: false,
      notes: item.notes ?? null,
    };
  });
}

/** "3 sets · 10/8/6 reps", or null when the plan gives no numbers. */
export function prescriptionLabel({ head, setRows }: PlanExercise): string | null {
  const sets = setRows.length || head.sets;
  const reps = setRows.length ? setRows.map((s) => s.reps ?? head.reps) : [head.reps];
  const known = reps.filter((r) => r != null);
  const repsText = new Set(reps).size === 1 ? reps[0] : reps.map((r) => r ?? "–").join("/");
  return (
    [sets ? `${sets} sets` : null, known.length ? `${repsText} reps` : null].filter(Boolean).join("  ·  ") || null
  );
}

export function toggleEntryComplete(entry: WorkoutEntryLog, completed: boolean): WorkoutEntryLog {
  return {
    ...entry,
    completed,
    sets: entry.sets.map((s) => ({ ...s, completed: completed ? true : s.completed })),
  };
}

export function toggleSetComplete(entry: WorkoutEntryLog, setNumber: number, completed: boolean): WorkoutEntryLog {
  const sets = entry.sets.map((s) => (s.set_number === setNumber ? { ...s, completed } : s));
  const allDone = sets.length > 0 && sets.every((s) => s.completed);
  return { ...entry, sets, completed: allDone };
}

export function updateSetField(
  entry: WorkoutEntryLog,
  setNumber: number,
  field: "reps" | "weight_kg",
  value: string,
): WorkoutEntryLog {
  const parsed = value.trim() === "" ? null : Number(value);
  const num = parsed != null && !Number.isNaN(parsed) ? parsed : null;
  const sets = entry.sets.map((s) => (s.set_number === setNumber ? { ...s, [field]: num } : s));
  return { ...entry, sets };
}
