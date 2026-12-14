import ArrowForwardIcon from "@mui/icons-material/ArrowForward";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink } from "react-router-dom";

import { CoachingPlanPreview } from "../../../components/CoachingPlanPreview";
import { useClientMe } from "../../../contexts/ClientMeContext";
import { nextProgramDay } from "../../../lib/clientPortalApi";
import { workoutLinesFromApiItems } from "../../../lib/workoutLineModel";

export function ClientWorkoutPlanPage() {
  const { t } = useTranslation();
  const { me } = useClientMe();

  const lines = useMemo(
    () =>
      workoutLinesFromApiItems(
        (me?.coaching_plan.workout_items ?? []) as Parameters<typeof workoutLinesFromApiItems>[0],
      ),
    [me?.coaching_plan.workout_items],
  );
  const dayCount = Math.max(
    me?.coaching_plan.workout_days?.length ?? 0,
    ...lines.map((l) => (l.day_index ?? 0) + 1),
    1,
  );
  const [day, setDay] = useState(0);
  useEffect(() => setDay(nextProgramDay(dayCount)), [dayCount]);

  if (!me) return null;

  const plan = me.coaching_plan;
  const hasWorkout =
    Boolean(plan.workout_plan?.trim()) ||
    Boolean(plan.workout_rich_html?.trim()) ||
    lines.length > 0;

  if (!hasWorkout) {
    return (
      <Box>
        <Typography variant="h5" gutterBottom>
          {t("clientPortal.workout")}
        </Typography>
        <Typography variant="body2" color="text.secondary">
          {t("clientPortal.noWorkoutYet")}
        </Typography>
      </Box>
    );
  }

  return (
    <Stack spacing={2}>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
        <Button component={RouterLink} to={dayCount > 1 ? `/client/training/log?day=${day}` : "/client/training/log"} variant="contained" endIcon={<ArrowForwardIcon />}>
          {t("clientPortal.logWorkout")}
        </Button>
        <Button component={RouterLink} to="/client/training/history" variant="outlined">
          {t("clientPortal.trainingHistory")}
        </Button>
      </Stack>
      <CoachingPlanPreview
        clientName={me.name}
        title={t("clientPortal.workoutPlanTitle")}
        eyebrow={me.coach_name}
        programVenue={plan.program_venue ?? "mixed"}
        workoutRichHtml={plan.workout_rich_html}
        workoutNotes={plan.workout_plan}
        workoutLines={lines}
        workoutDays={plan.workout_days}
        selectedDay={day}
        onSelectedDayChange={setDay}
        dietMeals={[]}
        showDiet={false}
      />
    </Stack>
  );
}
