import AddIcon from "@mui/icons-material/Add";
import AddAPhotoOutlinedIcon from "@mui/icons-material/AddAPhotoOutlined";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import CircularProgress from "@mui/material/CircularProgress";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ProgressMeasurements } from "../../components/progress/ProgressMeasurements";
import { ProgressPhotos } from "../../components/progress/ProgressPhotos";
import { useProgress } from "../../components/progress/useProgress";
import {
  apiDeleteProgressEntry,
  apiDeleteProgressPhoto,
  OWN_PROGRESS,
  type ProgressEntry,
  type ProgressPhoto,
} from "../../lib/progressApi";
import { useAppMessage } from "../../lib/useAppMessage";
import { ProgressEntryDialog } from "./ProgressEntryDialog";
import { ProgressPhotoDialog } from "./ProgressPhotoDialog";

type Removing = { kind: "entry"; item: ProgressEntry } | { kind: "photo"; item: ProgressPhoto };

export function ClientProgressPage() {
  const { t } = useTranslation();
  const message = useAppMessage();
  const { data, failed, reload } = useProgress(OWN_PROGRESS);
  const [editing, setEditing] = useState<ProgressEntry | "new" | null>(null);
  const [addingPhoto, setAddingPhoto] = useState(false);
  const [removing, setRemoving] = useState<Removing | null>(null);
  const [busy, setBusy] = useState(false);

  if (failed) {
    return (
      <Alert severity="error" action={<Button onClick={() => void reload()}>{t("progress.retry")}</Button>}>
        {t("progress.loadFailed")}
      </Alert>
    );
  }
  if (!data) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 6 }}>
        <CircularProgress />
      </Box>
    );
  }

  const remove = async () => {
    if (!removing) return;
    setBusy(true);
    try {
      if (removing.kind === "entry") await apiDeleteProgressEntry(removing.item.id);
      else await apiDeleteProgressPhoto(removing.item.id);
      setRemoving(null);
      await reload();
    } catch {
      message.error(t("progress.deleteFailed"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Stack spacing={2}>
      <Stack direction="row" alignItems="center" justifyContent="space-between" flexWrap="wrap" gap={1}>
        <Typography variant="h5">{t("progress.title")}</Typography>
        <Button variant="contained" startIcon={<AddIcon />} onClick={() => setEditing("new")}>
          {t("progress.add")}
        </Button>
      </Stack>

      {data.entries.length ? (
        <ProgressMeasurements
          entries={data.entries}
          onEdit={setEditing}
          onDelete={(item) => setRemoving({ kind: "entry", item })}
        />
      ) : (
        <Card variant="outlined">
          <CardContent>
            <Typography color="text.secondary">{t("progress.empty")}</Typography>
          </CardContent>
        </Card>
      )}

      <Card variant="outlined">
        <CardContent>
          <Stack
            direction="row"
            alignItems="center"
            justifyContent="space-between"
            flexWrap="wrap"
            gap={1}
            sx={{ mb: 1 }}
          >
            <Typography variant="h6">{t("progress.photosTitle")}</Typography>
            {data.photos_enabled ? (
              <Button
                size="small"
                variant="outlined"
                startIcon={<AddAPhotoOutlinedIcon />}
                onClick={() => setAddingPhoto(true)}
              >
                {t("progress.addPhoto")}
              </Button>
            ) : null}
          </Stack>
          <Typography variant="body2" color="text.secondary" sx={{ mb: data.photos.length ? 2 : 0 }}>
            {data.photos_enabled ? t("progress.photoPrivacy") : t("progress.photosOffInDemo")}
          </Typography>
          <ProgressPhotos
            source={OWN_PROGRESS}
            photos={data.photos}
            onDelete={(item) => setRemoving({ kind: "photo", item })}
          />
        </CardContent>
      </Card>

      {editing ? (
        <ProgressEntryDialog
          entry={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            void reload();
          }}
        />
      ) : null}
      {addingPhoto ? (
        <ProgressPhotoDialog
          onClose={() => setAddingPhoto(false)}
          onSaved={() => {
            setAddingPhoto(false);
            void reload();
          }}
        />
      ) : null}
      <Dialog open={Boolean(removing)} onClose={() => setRemoving(null)}>
        <DialogContent>
          <DialogContentText>
            {removing?.kind === "photo" ? t("progress.confirmDeletePhoto") : t("progress.confirmDeleteEntry")}
          </DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setRemoving(null)}>{t("progress.cancel")}</Button>
          <Button color="error" disabled={busy} onClick={() => void remove()}>
            {t("progress.delete")}
          </Button>
        </DialogActions>
      </Dialog>
    </Stack>
  );
}
