import { useLogin } from "@refinedev/core";
import LoadingButton from "@mui/lab/LoadingButton";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Divider from "@mui/material/Divider";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useTranslation } from "react-i18next";
import { Link as RouterLink, useSearchParams } from "react-router-dom";

import { AuthShell } from "../components/auth/AuthShell";
import { GoogleButton } from "../components/auth/GoogleButton";
import { useResumeSession } from "../components/auth/useResumeSession";

const devAuth = import.meta.env.VITE_DEV_AUTH === "true";

export function LoginPage() {
  const { mutate: login, isLoading } = useLogin();
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const { resuming, confirmed, google } = useResumeSession("coach");

  return (
    <AuthShell
      audience="coach"
      title={t("authShell.coachSignInTitle")}
      subtitle={t("authShell.coachSignInSubtitle")}
      busyText={resuming ? t(google ? "authShell.signingIn" : "authShell.confirming") : null}
      footer={
        <Stack spacing={1.25} alignItems="center">
          <Typography variant="body2" color="text.secondary">
            {t("register.noAccount")}{" "}
            <Link component={RouterLink} to="/register" fontWeight={700}>
              {t("authShell.createAccount")}
            </Link>
          </Typography>
          <Divider flexItem />
          <Typography variant="body2" color="text.secondary">
            {t("authShell.areYouClient")}{" "}
            <Link component={RouterLink} to="/client/login" fontWeight={700}>
              {t("clientAuth.loginTitle")}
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
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            {t("login.devHint")} <code>DEV_BYPASS_AUTH</code>.
          </Typography>
          <LoadingButton variant="contained" fullWidth size="large" loading={isLoading} onClick={() => login({})}>
            {t("login.devLogin")}
          </LoadingButton>
        </>
      ) : (
        <>
          <GoogleButton audience="coach" intent="login" />
          <Box
            component="form"
            onSubmit={(e) => {
              e.preventDefault();
              const fd = new FormData(e.currentTarget);
              login({ email: String(fd.get("email") ?? ""), password: String(fd.get("password") ?? "") });
            }}
          >
            <TextField name="email" label={t("login.email")} type="email" required fullWidth margin="normal" autoComplete="email" autoFocus />
            <TextField name="password" label={t("login.password")} type="password" required fullWidth margin="normal" autoComplete="current-password" />
            <Box sx={{ textAlign: "end", mt: 0.5 }}>
              <Link component={RouterLink} to="/forgot-password" variant="body2">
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
