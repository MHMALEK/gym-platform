import LoadingButton from "@mui/lab/LoadingButton";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import FormControlLabel from "@mui/material/FormControlLabel";
import List from "@mui/material/List";
import ListItem from "@mui/material/ListItem";
import ListItemText from "@mui/material/ListItemText";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { apiPrefix, authHeaders } from "../../lib/api";
import { fetchPlanAssignments, syncPlanToClients, type PlanAssignment } from "../../lib/coachingPlanApply";
import { useAppMessage } from "../../lib/useAppMessage";

/**
 * Shown on a plan's edit page when clients have it assigned. Clients keep their
 * own copy, so edits reach them only when the coach pushes them from here.
 */
export function PlanSyncBanner({ planId, refreshKey }: { planId: number; refreshKey?: unknown }) {
  const { t } = useTranslation();
  const message = useAppMessage();
  const [assignments, setAssignments] = useState<PlanAssignment[]>([]);
  const [open, setOpen] = useState(false);
  const [includeEdited, setIncludeEdited] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setAssignments(await fetchPlanAssignments(planId, apiPrefix, authHeaders));
  }, [planId]);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  if (assignments.length === 0) return null;
  const edited = assignments.filter((a) => a.edited);

  const run = async () => {
    setBusy(true);
    const r = await syncPlanToClients(planId, { include_edited: includeEdited }, apiPrefix, authHeaders);
    setBusy(false);
    if ("message" in r) {
      message.error(r.message);
      return;
    }
    message.success(t("workouts.sync.done", { count: r.updated.length }));
    setOpen(false);
    setIncludeEdited(false);
    void load();
  };

  return (
    <>
      <Alert
        severity="info"
        sx={{ mb: 2 }}
        action={
          <Button color="inherit" size="small" onClick={() => setOpen(true)} sx={{ fontWeight: 700, whiteSpace: "nowrap" }}>
            {t("workouts.sync.button", { count: assignments.length })}
          </Button>
        }
      >
        {t("workouts.sync.banner", { count: assignments.length })}
      </Alert>
      <Dialog open={open} onClose={() => !busy && setOpen(false)} maxWidth="xs" fullWidth>
        <DialogTitle>{t("workouts.sync.title")}</DialogTitle>
        <DialogContent>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            {t("workouts.sync.body")}
          </Typography>
          <List dense disablePadding>
            {assignments.map((a) => (
              <ListItem key={a.client_id} disableGutters>
                <ListItemText
                  primary={a.client_name}
                  secondary={a.edited ? t("workouts.sync.editedHint") : null}
                  secondaryTypographyProps={{ color: "warning.main" }}
                />
              </ListItem>
            ))}
          </List>
          {edited.length > 0 ? (
            <FormControlLabel
              sx={{ mt: 1 }}
              control={<Checkbox checked={includeEdited} onChange={(e) => setIncludeEdited(e.target.checked)} />}
              label={t("workouts.sync.includeEdited", { count: edited.length })}
            />
          ) : null}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setOpen(false)} disabled={busy}>
            {t("actions.cancel")}
          </Button>
          <LoadingButton variant="contained" onClick={run} loading={busy}>
            {t("workouts.sync.confirm", { count: includeEdited ? assignments.length : assignments.length - edited.length })}
          </LoadingButton>
        </DialogActions>
      </Dialog>
    </>
  );
}
