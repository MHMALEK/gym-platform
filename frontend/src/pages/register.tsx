import { useRegister } from "@refinedev/core";
import LoadingButton from "@mui/lab/LoadingButton";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useTranslation } from "react-i18next";
import { Link as RouterLink, useSearchParams } from "react-router-dom";

import { AuthShell } from "../components/auth/AuthShell";
import { GoogleButton } from "../components/auth/GoogleButton";
import { GOOGLE_UNLINKED } from "../lib/googleAuth";

const devAuth = import.meta.env.VITE_DEV_AUTH === "true";

export function RegisterPage() {
  const { mutate: register, isLoading } = useRegister();
  const { t } = useTranslation();
  const [params] = useSearchParams();

  return (
    <AuthShell
      audience="coach"
      title={t("register.title")}
      subtitle={t("register.subtitle")}
      footer={
        <Typography variant="body2" color="text.secondary" sx={{ textAlign: "center" }}>
          {t("register.haveAccount")}{" "}
          <Link component={RouterLink} to="/login" fontWeight={700}>
            {t("login.signIn")}
          </Link>
        </Typography>
      }
    >
      {params.get("google") === GOOGLE_UNLINKED ? <Alert severity="info" sx={{ mb: 2 }}>{t("authShell.googleNoCoach")}</Alert> : null}
      {devAuth ? (
        <>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            {t("login.devHint")} <code>DEV_BYPASS_AUTH</code>.
          </Typography>
          <LoadingButton variant="contained" fullWidth size="large" loading={isLoading} onClick={() => register({})}>
            {t("register.devRegister")}
          </LoadingButton>
        </>
      ) : (
        <>
          <GoogleButton audience="coach" intent="signup" />
          <Box
            component="form"
            onSubmit={(e) => {
              e.preventDefault();
              const fd = new FormData(e.currentTarget);
              register({
                name: String(fd.get("name") ?? ""),
                email: String(fd.get("email") ?? ""),
                password: String(fd.get("password") ?? ""),
              });
            }}
          >
            <TextField name="name" label={t("register.name")} required fullWidth margin="normal" autoComplete="name" autoFocus />
            <TextField name="email" label={t("login.email")} type="email" required fullWidth margin="normal" autoComplete="email" />
            <TextField
              name="password"
              label={t("login.password")}
              type="password"
              required
              fullWidth
              margin="normal"
              autoComplete="new-password"
              inputProps={{ minLength: 8 }}
              helperText={t("authShell.passwordHint")}
            />
            <LoadingButton type="submit" variant="contained" fullWidth size="large" sx={{ mt: 2.5, py: 1.3 }} loading={isLoading}>
              {t("authShell.createAccount")}
            </LoadingButton>
          </Box>
        </>
      )}
    </AuthShell>
  );
}
