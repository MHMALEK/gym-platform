import { useLogin } from "@refinedev/core";
import LoadingButton from "@mui/lab/LoadingButton";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Divider from "@mui/material/Divider";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink, useSearchParams } from "react-router-dom";

import { AuthShell } from "../../components/auth/AuthShell";
import { GoogleButton } from "../../components/auth/GoogleButton";
import { useResumeSession } from "../../components/auth/useResumeSession";

const devAuth = import.meta.env.VITE_DEV_AUTH === "true";

export function ClientLoginPage() {
  const { mutate: login, isLoading } = useLogin();
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const inviteFromUrl = params.get("invite") ?? "";
  const [devInvite, setDevInvite] = useState(inviteFromUrl);
  const { resuming, confirmed, google } = useResumeSession("client");
  const registerHref = `/client/register${inviteFromUrl ? `?invite=${encodeURIComponent(inviteFromUrl)}` : ""}`;

  return (
    <AuthShell
      audience="client"
      title={t("clientAuth.loginTitle")}
      subtitle={t("clientAuth.loginSubtitle")}
      busyText={resuming ? t(google ? "authShell.signingIn" : "authShell.confirming") : null}
      footer={
        <Stack spacing={1.25} alignItems="center">
          <Typography variant="body2" color="text.secondary">
            {t("clientAuth.noAccount")}{" "}
            <Link component={RouterLink} to={registerHref} fontWeight={700}>
              {t("clientAuth.registerTitle")}
            </Link>
          </Typography>
          <Divider flexItem />
          <Typography variant="body2" color="text.secondary">
            {t("authShell.areYouCoach")}{" "}
            <Link component={RouterLink} to="/login" fontWeight={700}>
              {t("clientAuth.coachPortal")}
            </Link>
          </Typography>
        </Stack>
      }
    >
      {params.get("check") === "1" ? <Alert severity="info" sx={{ mb: 2 }}>{t("authShell.checkEmail")}</Alert> : null}
      {confirmed && !resuming ? <Alert severity="success" sx={{ mb: 2 }}>{t("authShell.confirmedSignIn")}</Alert> : null}
      {google && !resuming ? <Alert severity="warning" sx={{ mb: 2 }}>{t("authShell.googleNotFinished")}</Alert> : null}
      {devAuth ? (
        <>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            {t("clientAuth.devHint")}
          </Typography>
          <TextField
            label={t("clientAuth.inviteCode")}
            fullWidth
            margin="normal"
            value={devInvite}
            onChange={(e) => setDevInvite(e.target.value)}
            helperText={t("clientAuth.devInviteHint")}
          />
          <LoadingButton variant="contained" fullWidth size="large" loading={isLoading} sx={{ mt: 1 }} onClick={() => login({ invite_code: devInvite.trim() })}>
            {t("clientAuth.devLogin")}
          </LoadingButton>
        </>
      ) : (
        <>
          <GoogleButton audience="client" intent="login" inviteCode={inviteFromUrl} />
          <Box
            component="form"
            onSubmit={(e) => {
              e.preventDefault();
              const fd = new FormData(e.currentTarget);
              login({ email: String(fd.get("email") ?? ""), password: String(fd.get("password") ?? ""), invite_code: inviteFromUrl });
            }}
          >
            <TextField name="email" label={t("login.email")} type="email" required fullWidth margin="normal" autoComplete="email" autoFocus />
            <TextField name="password" label={t("login.password")} type="password" required fullWidth margin="normal" autoComplete="current-password" />
            <Box sx={{ textAlign: "end", mt: 0.5 }}>
              <Link component={RouterLink} to="/client/forgot-password" variant="body2">
                {t("login.forgotPassword")}
              </Link>
            </Box>
            <LoadingButton type="submit" variant="contained" fullWidth size="large" sx={{ mt: 2.5, py: 1.3 }} loading={isLoading}>
              {t("login.signIn")}
            </LoadingButton>
          </Box>
        </>
      )}
    </AuthShell>
  );
}
