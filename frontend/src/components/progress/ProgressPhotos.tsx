import CloseIcon from "@mui/icons-material/Close";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import ButtonBase from "@mui/material/ButtonBase";
import CircularProgress from "@mui/material/CircularProgress";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import IconButton from "@mui/material/IconButton";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { apiProgressPhotoImage, type ProgressPhoto } from "../../lib/progressApi";

const PAGE = 12;

function usePhotoUrl(source: string, id: number) {
  const [state, setState] = useState<{ url: string | null; failed: boolean }>({ url: null, failed: false });
  useEffect(() => {
    const ctrl = new AbortController();
    let url: string | null = null;
    setState({ url: null, failed: false });
    apiProgressPhotoImage(source, id, ctrl.signal)
      .then((blob) => {
        if (ctrl.signal.aborted) return;
        url = URL.createObjectURL(blob);
        setState({ url, failed: false });
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setState({ url: null, failed: true });
      });
    return () => {
      ctrl.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [source, id]);
  return state;
}

function PhotoImage({ source, id, alt, fit }: { source: string; id: number; alt: string; fit: "cover" | "contain" }) {
  const { t } = useTranslation();
  const { url, failed } = usePhotoUrl(source, id);
  if (failed) {
    return (
      <Typography variant="caption" color="text.secondary" sx={{ p: 1 }}>
        {t("progress.photoFailed")}
      </Typography>
    );
  }
  if (!url) return <CircularProgress size={24} />;
  return (
    <Box
      component="img"
      src={url}
      alt={alt}
      sx={
        fit === "cover"
          ? { width: "100%", height: "100%", objectFit: "cover", display: "block" }
          : { maxWidth: "100%", maxHeight: "70vh", display: "block" }
      }
    />
  );
}

type Props = {
  source: string;
  /** Newest first. */
  photos: ProgressPhoto[];
  onDelete?: (photo: ProgressPhoto) => void;
};

export function ProgressPhotos({ source, photos, onDelete }: Props) {
  const { t } = useTranslation();
  const [limit, setLimit] = useState(PAGE);
  const [openId, setOpenId] = useState<number | null>(null);
  const open = photos.find((p) => p.id === openId);
  const label = (p: ProgressPhoto) => `${t(`progress.poses.${p.pose}`)} · ${dayjs(p.taken_on).format("MMM D, YYYY")}`;

  return (
    <>
      <Box sx={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(130px, 1fr))", gap: 1.5 }}>
        {photos.slice(0, limit).map((p) => (
          <Box key={p.id}>
            <ButtonBase
              onClick={() => setOpenId(p.id)}
              aria-label={label(p)}
              sx={{
                width: "100%",
                aspectRatio: "3 / 4",
                borderRadius: 1,
                overflow: "hidden",
                bgcolor: "action.hover",
                border: 1,
                borderColor: "divider",
              }}
            >
              <PhotoImage source={source} id={p.id} alt={label(p)} fit="cover" />
            </ButtonBase>
            <Typography variant="caption" color="text.secondary">
              {label(p)}
            </Typography>
          </Box>
        ))}
      </Box>
      {photos.length > limit ? (
        <Stack alignItems="center" sx={{ mt: 1 }}>
          <Button size="small" onClick={() => setLimit((n) => n + PAGE)}>
            {t("progress.morePhotos")}
          </Button>
        </Stack>
      ) : null}

      <Dialog open={Boolean(open)} onClose={() => setOpenId(null)} maxWidth="md">
        {open ? (
          <>
            <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 2 }}>
              <Box sx={{ flex: 1 }}>{label(open)}</Box>
              <IconButton aria-label={t("progress.close")} onClick={() => setOpenId(null)}>
                <CloseIcon />
              </IconButton>
            </DialogTitle>
            <DialogContent sx={{ display: "grid", placeItems: "center", minWidth: 240, minHeight: 200 }}>
              <PhotoImage source={source} id={open.id} alt={label(open)} fit="contain" />
            </DialogContent>
            {onDelete ? (
              <DialogActions>
                <Button
                  color="error"
                  startIcon={<DeleteOutlineIcon />}
                  onClick={() => {
                    setOpenId(null);
                    onDelete(open);
                  }}
                >
                  {t("progress.deletePhoto")}
                </Button>
              </DialogActions>
            ) : null}
          </>
        ) : null}
      </Dialog>
    </>
  );
}
