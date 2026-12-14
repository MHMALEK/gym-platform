import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useShow } from "@refinedev/core";
import { Show } from "@refinedev/mui";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { AssignPlanToClientsDialog } from "../../components/AssignPlanToClientsDialog";
import { workoutLinesFromApiItems } from "../../components/WorkoutItemsEditor";
import { WorkoutDaysEditor, type PlanDay } from "../../components/workout-builder/WorkoutDaysEditor";
import { safeHtml } from "../../lib/safeHtml";
import { trainingPlanPreviewPath } from "./preview";

type Item = {
  id: number;
  exercise_id: number;
  sort_order: number;
  sets: number | null;
  reps: number | null;
  duration_sec: number | null;
  rest_sec: number | null;
  weight_kg?: number | null;
  rpe?: number | null;
  tempo?: string | null;
  notes: string | null;
  block_id?: string | null;
  block_type?: string | null;
  block_sequence?: number | null;
  exercise?: { id: number; name: string };
};

type PlanRecord = {
  id?: number;
  name?: string;
  description?: string;
  workout_rich_html?: string | null;
  venue_type?: string;
  items?: Item[];
  days?: PlanDay[];
};

export function TrainingPlanShow() {
  const { t } = useTranslation();
  const [assignOpen, setAssignOpen] = useState(false);
  const { query } = useShow({ resource: "training-plans" });
  const record = query?.data?.data as PlanRecord | undefined;

  const initialLines = useMemo(
    () => workoutLinesFromApiItems(record?.items ?? []),
    [record?.items],
  );

  return (
    <>
      <Show
        isLoading={query?.isLoading}
        headerButtons={({ defaultButtons }) => (
          <>
            {defaultButtons}
            {record?.id ? (
              <>
                <Button component={Link} to={trainingPlanPreviewPath(record.id)} variant="contained" size="small" sx={{ textTransform: "none" }}>
                  {t("trainingPlans.shared.openPreviewPage")}
                </Button>
                <Button variant="outlined" size="small" sx={{ textTransform: "none" }} onClick={() => setAssignOpen(true)}>
                  {t("assignPlanToClients.assignToClientsButton")}
                </Button>
              </>
            ) : null}
          </>
        )}
      >
      <Typography variant="h6">{record?.name}</Typography>
      <Typography variant="body1" sx={{ mt: 1 }}>
        {record?.description}
      </Typography>
      <Typography variant="body2" color="text.secondary" sx={{ display: "block", mb: 2 }}>
        {t("workouts.planVenueLabel")}: {t(`workouts.venue.${record?.venue_type ?? "mixed"}`)}
      </Typography>

      {record?.workout_rich_html ? (
        <div style={{ marginBottom: 20 }}>
          <Typography variant="h6" sx={{ mb: 1 }}>
            {t("workouts.richSectionTitle")}
          </Typography>
          <div className="workout-rich-preview" dangerouslySetInnerHTML={{ __html: safeHtml(record.workout_rich_html) }} />
        </div>
      ) : null}

      {record?.id ? (
        <WorkoutDaysEditor
          mode="training-plan"
          planId={record.id}
          planVenue={record.venue_type ?? null}
          initialItems={initialLines}
          initialDays={record.days ?? []}
          showSaveButton
        />
      ) : null}
      </Show>
      {record?.id ? (
        <AssignPlanToClientsDialog
          open={assignOpen}
          onClose={() => setAssignOpen(false)}
          mode="training"
          resourceId={record.id}
          resourceName={record.name}
        />
      ) : null}
    </>
  );
}
