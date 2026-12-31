import ContentCopyIcon from "@mui/icons-material/ContentCopy";
import LoadingButton from "@mui/lab/LoadingButton";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { registerPath } from "../../components/coachSite/siteLinks";
import {
  apiCreateClientInvite,
  apiDisconnectClientAccount,
  apiPortalAccess,
  type PortalAccess,
} from "../../lib/clientAccessApi";
import { copyText } from "../../lib/copyText";
import { useAppMessage } from "../../lib/useAppMessage";

type Confirm = "renew" | "disconnect";

/** The client's personal sign-up link, or the account that is connected to this client. */
export function ClientAccessPanel({ clientId }: { clientId: number }) {
  const { t, i18n } = useTranslation();
  const message = useAppMessage();
  const [access, setAccess] = useState<PortalAccess | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<Confirm | null>(null);

  const load = useCallback(() => {
    apiPortalAccess(clientId)
      .then((a) => {
        setAccess(a);
        setFailed(false);
      })
      .catch(() => setFailed(true));
  }, [clientId]);

  useEffect(load, [load]);

  const run = async (action: () => Promise<PortalAccess>) => {
    setBusy(true);
    try {
      setAccess(await action());
      setConfirm(null);
    } catch {
      message.error(t("clients.access.failed"));
      // The client may have signed up in the meantime.
      load();
    } finally {
      setBusy(false);
    }
  };

  if (failed) {
    return (
      <Alert severity="error" sx={{ mb: 2 }} action={<Button onClick={load}>{t("progress.retry")}</Button>}>
        {t("clients.access.failed")}
      </Alert>
    );
  }
  if (!access) return null;

  const link = access.invite_code ? `${window.location.origin}${registerPath(access.invite_code)}` : null;
  const expires = access.invite_expires_at
    ? new Date(`${access.invite_expires_at}Z`).toLocaleDateString(i18n.language, { month: "long", day: "numeric" })
    : "";
  const copy = async () => {
    if (link && (await copyText(link))) message.success(t("coachSite.share.copied"));
    else message.error(t("coachSite.share.copyFailed"));
  };

  return (
    <Paper variant="outlined" sx={{ p: 2, mb: 2 }}>
      <Stack spacing={1.5}>
        <Typography variant="subtitle1" component="h2" fontWeight={600}>
          {t("clients.access.title")}
        </Typography>
        {access.connected ? (
          <Stack direction="row" spacing={1.5} useFlexGap flexWrap="wrap" alignItems="center" justifyContent="space-between">
            <Typography variant="body2" color="text.secondary">
              {access.account_email
                ? t("clients.access.connectedAs", { email: access.account_email })
                : t("clients.access.connected")}
            </Typography>
            <Button size="small" color="error" onClick={() => setConfirm("disconnect")}>
              {t("clients.access.disconnect")}
            </Button>
          </Stack>
        ) : (
          <>
            <Typography variant="body2" color="text.secondary">
              {t("clients.access.intro")}
            </Typography>
            {link ? (
              <>
                <TextField
                  label={t("clients.access.link")}
                  value={link}
                  size="small"
                  fullWidth
                  helperText={t("clients.access.linkHelp", { date: expires })}
                  slotProps={{ input: { readOnly: true }, htmlInput: { dir: "ltr" } }}
                />
                <Stack direction="row" spacing={1}>
                  <Button variant="contained" size="small" startIcon={<ContentCopyIcon />} onClick={() => void copy()}>
                    {t("clients.access.copy")}
                  </Button>
                  <Button size="small" onClick={() => setConfirm("renew")}>
                    {t("clients.access.renew")}
                  </Button>
                </Stack>
              </>
            ) : (
              <LoadingButton
                variant="contained"
                size="small"
                loading={busy}
                sx={{ alignSelf: "flex-start" }}
                onClick={() => void run(() => apiCreateClientInvite(clientId))}
              >
                {t("clients.access.create")}
              </LoadingButton>
            )}
          </>
        )}
      </Stack>

      <Dialog open={confirm !== null} onClose={() => setConfirm(null)}>
        {confirm ? (
          <>
            <DialogTitle>{t(`clients.access.${confirm}Title`)}</DialogTitle>
            <DialogContent>
              <DialogContentText>{t(`clients.access.${confirm}Body`)}</DialogContentText>
            </DialogContent>
            <DialogActions>
              <Button onClick={() => setConfirm(null)}>{t("clients.access.cancel")}</Button>
              <LoadingButton
                loading={busy}
                color={confirm === "disconnect" ? "error" : "primary"}
                onClick={() =>
                  void run(() =>
                    confirm === "disconnect"
                      ? apiDisconnectClientAccount(clientId)
                      : apiCreateClientInvite(clientId, true),
                  )
                }
              >
                {t(`clients.access.${confirm}`)}
              </LoadingButton>
            </DialogActions>
          </>
        ) : null}
      </Dialog>
    </Paper>
  );
}
