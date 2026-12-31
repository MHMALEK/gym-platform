import { Pressable, ScrollView, StyleSheet, Text } from "react-native";

import { colors, radii, spacing, typography } from "@/constants/theme";
import type { ProgramDay } from "@/lib/programDays";

type Props = {
  days: ProgramDay[];
  selected: number;
  onSelect: (day: number) => void;
};

export function DayPicker({ days, selected, onSelect }: Props) {
  return (
    <ScrollView
      horizontal
      showsHorizontalScrollIndicator={false}
      style={styles.scroll}
      contentContainerStyle={styles.row}
      accessibilityRole="tablist"
    >
      {days.map((day) => {
        const active = day.index === selected;
        return (
          <Pressable
            key={day.index}
            accessibilityRole="tab"
            aria-selected={active}
            onPress={() => onSelect(day.index)}
            style={[styles.chip, active && styles.chipActive]}
          >
            <Text style={[styles.text, active && styles.textActive]}>{day.title}</Text>
          </Pressable>
        );
      })}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  // Bleeds to the screen edges so long day lists scroll under the page padding.
  scroll: { marginHorizontal: -spacing.md, marginBottom: spacing.md, flexGrow: 0 },
  row: { gap: spacing.sm, paddingHorizontal: spacing.md },
  chip: {
    minHeight: 44,
    justifyContent: "center",
    paddingHorizontal: spacing.md,
    borderRadius: radii.full,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
  },
  chipActive: { backgroundColor: colors.primaryDark, borderColor: colors.primaryDark },
  text: { ...typography.label },
  textActive: { color: "#fff" },
});
