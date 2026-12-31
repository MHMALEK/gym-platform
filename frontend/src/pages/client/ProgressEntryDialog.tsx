import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import FormHelperText from "@mui/material/FormHelperText";
import Grid from "@mui/material/Grid2";
import InputAdornment from "@mui/material/InputAdornment";
import TextField from "@mui/material/TextField";
import dayjs from "dayjs";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { parseDecimal } from "../../lib/decimalInput";
import {
  apiSaveProgressEntry,
  MEASUREMENTS,
  type Measurement,
  type ProgressEntry,
  type ProgressEntryInput,
} from "../../lib/progressApi";
import { useAppMessage } from "../../lib/useAppMessage";

/** Same limits as the API (backend/app/schemas/client_progress.py). */
const LIMITS: Record<Measurement, [number, number]> = {
  weight_kg: [20, 500],
  body_fat_pct: [1, 80],
  waist_cm: [10, 300],
  chest_cm: [10, 300],
  hips_cm: [10, 300],
  arm_cm: [10, 300],
  thigh_cm: [10, 300],
};

type Props = {
  /** Edit this entry; null logs a new one. */
  entry: ProgressEntry | null;
  onClose: () => void;
  onSaved: () => void;
};

export function ProgressEntryDialog({ entry, onClose, onSaved }: Props) {
  const { t } = useTranslation();
  const message = useAppMessage();
  const today = dayjs().format("YYYY-MM-DD");
  const [date, setDate] = useState(entry?.recorded_on ?? today);
  const [notes, setNotes] = useState(entry?.notes ?? "");
  const [values, setValues] = useState(
    () => Object.fromEntries(MEASUREMENTS.map((m) => [m, entry?.[m]?.toString() ?? ""])) as Record<Measurement, string>,
  );
  const [errors, setErrors] = useState<Partial<Record<Measurement | "form" | "date", string>>>({});
  const [saving, setSaving] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const next: typeof errors = {};
    const parsed = {} as Record<Measurement, number | null>;
    for (const m of MEASUREMENTS) {
      const v = parseDecimal(values[m]);
      const [min, max] = LIMITS[m];
      if (v != null && !(v >= min && v <= max)) next[m] = t("progress.range", { min, max });
      parsed[m] = v;
    }
    if (!date || date > today) next.date = t("progress.badDate");
    if (MEASUREMENTS.every((m) => parsed[m] == null)) next.form = t("progress.needOne");
    setErrors(next);
    if (Object.keys(next).length) return;

    setSaving(true);
    try {
      const body: ProgressEntryInput = { recorded_on: date, notes: notes.trim() || null, ...parsed };
      await apiSaveProgressEntry(body, entry?.id);
      message.success(t("progress.saved"));
      onSaved();
    } catch {
      message.error(t("progress.saveFailed"));
      setSaving(false);
    }
  };

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <form onSubmit={submit} noValidate>
        <DialogTitle>{entry ? t("progress.editTitle") : t("progress.addTitle")}</DialogTitle>
        <DialogContent>
          <Grid container spacing={2} sx={{ pt: 1 }}>
            <Grid size={12}>
              <TextField
                fullWidth
                type="date"
                label={t("progress.date")}
                value={date}
                onChange={(e) => setDate(e.target.value)}
                error={Boolean(errors.date)}
                helperText={errors.date}
                slotProps={{ inputLabel: { shrink: true }, htmlInput: { max: today } }}
              />
            </Grid>
            {MEASUREMENTS.map((m) => (
              <Grid key={m} size={{ xs: 6, sm: 4 }}>
                <TextField
                  fullWidth
                  autoFocus={m === "weight_kg"}
                  label={t(`progress.fields.${m}`)}
                  value={values[m]}
                  onChange={(e) => {
                    const v = e.target.value;
                    setValues((s) => ({ ...s, [m]: v }));
                    setErrors((s) => ({ ...s, [m]: undefined, form: undefined }));
                  }}
                  error={Boolean(errors[m])}
                  helperText={errors[m]}
                  slotProps={{
                    htmlInput: { inputMode: "decimal", autoComplete: "off" },
                    input: {
                      endAdornment: <InputAdornment position="end">{t(`progress.units.${m}`)}</InputAdornment>,
                    },
                  }}
                />
              </Grid>
            ))}
            <Grid size={12}>
              <TextField
                fullWidth
                multiline
                minRows={2}
                label={t("progress.notes")}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                slotProps={{ htmlInput: { maxLength: 2000 } }}
              />
              {errors.form ? <FormHelperText error>{errors.form}</FormHelperText> : null}
            </Grid>
          </Grid>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>{t("progress.cancel")}</Button>
          <Button type="submit" variant="contained" disabled={saving}>
            {t("progress.save")}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
