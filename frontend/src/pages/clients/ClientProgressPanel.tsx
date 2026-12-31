import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import CircularProgress from "@mui/material/CircularProgress";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useTranslation } from "react-i18next";

import { ProgressMeasurements } from "../../components/progress/ProgressMeasurements";
import { ProgressPhotos } from "../../components/progress/ProgressPhotos";
import { useProgress } from "../../components/progress/useProgress";
import { coachProgressPath } from "../../lib/progressApi";

/** What the client logged about themselves. Read-only for the coach. */
export function ClientProgressPanel({ clientId }: { clientId: number }) {
  const { t } = useTranslation();
  const source = coachProgressPath(clientId);
  const { data, failed, reload } = useProgress(source);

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
  if (!data.entries.length && !data.photos.length) {
    return <Alert severity="info">{t("progress.coachEmpty")}</Alert>;
  }
  return (
    <Stack spacing={2}>
      {data.entries.length ? <ProgressMeasurements entries={data.entries} /> : null}
      {data.photos.length ? (
        <Card variant="outlined">
          <CardContent>
            <Typography variant="h6">{t("progress.photosTitle")}</Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              {t("progress.coachPhotoPrivacy")}
            </Typography>
            <ProgressPhotos source={source} photos={data.photos} />
          </CardContent>
        </Card>
      ) : null}
    </Stack>
  );
}
