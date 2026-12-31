import { useRouter } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";

import { DayPicker } from "@/components/plans/DayPicker";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { colors, radii, spacing, typography } from "@/constants/theme";
import type { ClientCoachingPlan } from "@/lib/api";
import { programDays } from "@/lib/programDays";
import { groupPlanItems, prescriptionLabel } from "@/lib/trainingLog";
import { useNextProgramDay } from "@/lib/useNextProgramDay";

function stripHtml(html: string): string {
  return html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
}

type Props = {
  clientId: number | undefined;
  plan: ClientCoachingPlan | undefined;
};

export function WorkoutPlanView({ clientId, plan }: Props) {
  const router = useRouter();
  const days = useMemo(() => (plan ? programDays(plan) : []), [plan]);
  const nextDay = useNextProgramDay(clientId, days);
  const [selected, setSelected] = useState(0);
  useEffect(() => {
    if (nextDay != null) setSelected(nextDay);
  }, [nextDay]);

  if (!plan) {
    return <EmptyState icon="barbell-outline" title="Loading plan…" />;
  }

  const multiDay = days.length > 1;
  const day = days[Math.min(selected, days.length - 1)];
  const exercises = groupPlanItems(day.items);
  const hasContent =
    Boolean(plan.workout_plan?.trim()) ||
    Boolean(plan.workout_rich_html?.trim()) ||
    (plan.workout_items?.length ?? 0) > 0;

  if (!hasContent) {
    return (
      <EmptyState
        icon="barbell-outline"
        title="No workout yet"
        message="Your coach will assign your training program here."
      />
    );
  }

  const notes = plan.workout_rich_html ? stripHtml(plan.workout_rich_html) : (plan.workout_plan ?? "");

  return (
    <ScrollView contentContainerStyle={styles.scroll} showsVerticalScrollIndicator={false}>
      <View style={styles.actions}>
        <Button
          label="Log workout"
          disabled={multiDay && exercises.length === 0}
          onPress={() =>
            router.push(
              multiDay ? { pathname: "/(tabs)/plans/log", params: { day: String(day.index) } } : "/(tabs)/plans/log",
            )
          }
          style={styles.actionBtn}
        />
        <Button
          label="History"
          variant="secondary"
          onPress={() => router.push("/(tabs)/plans/history")}
          style={styles.actionBtn}
        />
      </View>

      <View style={styles.venuePill}>
        <Text style={styles.venueText}>{plan.program_venue.replace(/_/g, " ")}</Text>
      </View>
      {notes ? <Text style={styles.notes}>{notes}</Text> : null}
      {multiDay ? (
        <>
          <DayPicker days={days} selected={day.index} onSelect={setSelected} />
          <Text style={styles.dayEyebrow}>
            Day {day.index + 1} of {days.length}
          </Text>
          <Text style={styles.dayTitle}>{day.title}</Text>
          {day.notes ? <Text style={styles.notes}>{day.notes}</Text> : null}
          {exercises.length === 0 ? <Text style={styles.notes}>No exercises on this day.</Text> : null}
        </>
      ) : null}
      {exercises.map((exercise, idx) => (
        <View key={`${day.index}-${idx}`} style={styles.row}>
          <View style={styles.index}>
            <Text style={styles.indexText}>{idx + 1}</Text>
          </View>
          <View style={styles.content}>
            <Text style={styles.exName}>
              {exercise.head.exercise_name ?? `Exercise #${exercise.head.exercise_id}`}
            </Text>
            <Text style={styles.meta}>{prescriptionLabel(exercise) ?? "See coach notes"}</Text>
            {exercise.head.notes ? <Text style={styles.itemNotes}>{exercise.head.notes}</Text> : null}
          </View>
        </View>
      ))}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  scroll: { padding: spacing.md, paddingBottom: spacing.xxl },
  actions: { flexDirection: "row", gap: spacing.sm, marginBottom: spacing.md },
  actionBtn: { flex: 1 },
  venuePill: {
    alignSelf: "flex-start",
    backgroundColor: colors.primaryLight,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
    borderRadius: radii.full,
    marginBottom: spacing.md,
  },
  venueText: { ...typography.caption, color: colors.primaryDark, textTransform: "capitalize" },
  notes: { ...typography.body, color: colors.textSecondary, marginBottom: spacing.md },
  dayEyebrow: { ...typography.caption, color: colors.textSecondary },
  dayTitle: { ...typography.title, marginTop: 2, marginBottom: spacing.md },
  row: {
    flexDirection: "row",
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    padding: spacing.md,
    marginBottom: spacing.sm,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
  },
  index: {
    width: 32,
    height: 32,
    borderRadius: radii.full,
    backgroundColor: colors.primaryLight,
    alignItems: "center",
    justifyContent: "center",
    marginRight: spacing.sm,
  },
  indexText: { fontSize: 14, fontWeight: "700", color: colors.primaryDark },
  content: { flex: 1 },
  exName: { ...typography.subtitle, fontSize: 16 },
  meta: { ...typography.bodySmall, marginTop: 4 },
  itemNotes: { ...typography.caption, color: colors.textSecondary, marginTop: spacing.sm, lineHeight: 18 },
});
