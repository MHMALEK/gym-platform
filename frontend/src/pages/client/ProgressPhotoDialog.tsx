import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import dayjs from "dayjs";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { apiUploadProgressPhoto, PHOTO_POSES, type PhotoPose } from "../../lib/progressApi";
import { shrinkPhoto } from "../../lib/shrinkPhoto";
import { useAppMessage } from "../../lib/useAppMessage";

export function ProgressPhotoDialog({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const { t } = useTranslation();
  const message = useAppMessage();
  const today = dayjs().format("YYYY-MM-DD");
  const [file, setFile] = useState<File | null>(null);
  const [date, setDate] = useState(today);
  const [pose, setPose] = useState<PhotoPose>("front");
  const [saving, setSaving] = useState(false);
  const dateOk = Boolean(date) && date <= today;

  const save = async () => {
    if (!file) return;
    setSaving(true);
    let small: Blob;
    try {
      small = await shrinkPhoto(file);
    } catch {
      message.error(t("progress.photoUnreadable"));
      setSaving(false);
      return;
    }
    try {
      await apiUploadProgressPhoto(small, date, pose);
      message.success(t("progress.photoSaved"));
      onSaved();
    } catch {
      message.error(t("progress.photoSaveFailed"));
      setSaving(false);
    }
  };

  return (
    <Dialog open onClose={saving ? undefined : onClose} fullWidth maxWidth="xs">
      <DialogTitle>{t("progress.addPhoto")}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          <Typography variant="body2" color="text.secondary">
            {t("progress.photoPrivacy")}
          </Typography>
          <Button component="label" variant="outlined">
            {file ? file.name : t("progress.choosePhoto")}
            <input
              type="file"
              accept="image/*"
              hidden
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </Button>
          <TextField
            select
            label={t("progress.pose")}
            value={pose}
            onChange={(e) => setPose(e.target.value as PhotoPose)}
          >
            {PHOTO_POSES.map((p) => (
              <MenuItem key={p} value={p}>
                {t(`progress.poses.${p}`)}
              </MenuItem>
            ))}
          </TextField>
          <TextField
            type="date"
            label={t("progress.date")}
            value={date}
            onChange={(e) => setDate(e.target.value)}
            error={!dateOk}
            helperText={dateOk ? undefined : t("progress.badDate")}
            slotProps={{ inputLabel: { shrink: true }, htmlInput: { max: today } }}
          />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={saving}>
          {t("progress.cancel")}
        </Button>
        <Button variant="contained" onClick={() => void save()} disabled={!file || !dateOk || saving}>
          {saving ? t("progress.uploading") : t("progress.save")}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
