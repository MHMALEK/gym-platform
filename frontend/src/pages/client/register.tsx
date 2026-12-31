import LoadingButton from "@mui/lab/LoadingButton";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import CircularProgress from "@mui/material/CircularProgress";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useRegister } from "@refinedev/core";
import { useEffect, useState } from "react";
import { Link as RouterLink, useSearchParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { AuthShell } from "../../components/auth/AuthShell";
import { GoogleButton } from "../../components/auth/GoogleButton";
import { apiCoachPreview, type CoachPublicPreview } from "../../lib/authApi";
import { GOOGLE_UNLINKED } from "../../lib/googleAuth";

const devAuth = import.meta.env.VITE_DEV_AUTH === "true";

export function ClientRegisterPage() {
  const { mutate: register, isLoading } = useRegister();
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const initialInvite = params.get("invite") ?? "";
  const [inviteCode, setInviteCode] = useState(initialInvite);
  const [coachPreview, setCoachPreview] = useState<CoachPublicPreview | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);

  useEffect(() => {
    const code = inviteCode.trim();
    if (!code) {
      setCoachPreview(null);
      setPreviewError(null);
      return;
    }
    let cancelled = false;
    setPreviewLoading(true);
    setPreviewError(null);
    apiCoachPreview(code)
      .then((p) => {
        if (!cancelled) setCoachPreview(p);
      })
      .catch(() => {
        if (!cancelled) {
          setCoachPreview(null);
          setPreviewError(t("clientAuth.invalidInvite"));
        }
      })
      .finally(() => {
        if (!cancelled) setPreviewLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [inviteCode, t]);

  const signInHref = `/client/login${inviteCode.trim() ? `?invite=${encodeURIComponent(inviteCode.trim())}` : ""}`;
  const inviteLocked = Boolean(initialInvite) && Boolean(coachPreview);

  return (
    <AuthShell
      audience="client"
      title={coachPreview ? t("clientAuth.joiningCoach", { name: coachPreview.name }) : t("clientAuth.registerTitle")}
      subtitle={coachPreview?.tagline || t("clientAuth.registerSubtitle")}
      footer={
        <Typography variant="body2" color="text.secondary" sx={{ textAlign: "center" }}>
          {t("clientAuth.haveAccount")}{" "}
          <Link component={RouterLink} to={signInHref} fontWeight={700}>
            {t("login.signIn")}
          </Link>
        </Typography>
      }
    >
      {params.get("google") === GOOGLE_UNLINKED ? <Alert severity="info" sx={{ mb: 2 }}>{t("authShell.googleNoClient")}</Alert> : null}
      {inviteLocked ? null : (
        <TextField
          label={t("clientAuth.inviteCode")}
          value={inviteCode}
          onChange={(e) => setInviteCode(e.target.value)}
          required
          fullWidth
          margin="normal"
          helperText={t("clientAuth.inviteHint")}
        />
      )}
      {previewLoading ? (
        <Box sx={{ display: "flex", justifyContent: "center", py: 1 }}>
          <CircularProgress size={22} />
        </Box>
      ) : null}
      {previewError ? <Alert severity="error">{previewError}</Alert> : null}
      {coachPreview?.client_name ? (
        <Alert severity="info">{t("clientAuth.personalInvite", { name: coachPreview.client_name })}</Alert>
      ) : null}
      {coachPreview && !inviteLocked ? (
        <Alert severity="success">{t("clientAuth.joiningCoach", { name: coachPreview.name })}</Alert>
      ) : null}

      {devAuth ? (
        <LoadingButton
          variant="contained"
          fullWidth
          size="large"
          sx={{ mt: 2 }}
          loading={isLoading}
          disabled={!inviteCode.trim()}
          onClick={() => register({ invite_code: inviteCode.trim() })}
        >
          {t("clientAuth.devRegister")}
        </LoadingButton>
      ) : (
        <>
          <GoogleButton audience="client" intent="signup" inviteCode={inviteCode.trim()} disabled={!coachPreview} />
          <Box
            component="form"
            sx={{ mt: 1 }}
            onSubmit={(e) => {
              e.preventDefault();
              const fd = new FormData(e.currentTarget);
              register({
                name: String(fd.get("name") ?? ""),
                email: String(fd.get("email") ?? ""),
                password: String(fd.get("password") ?? ""),
                invite_code: inviteCode.trim(),
              });
            }}
          >
            {/* A personal invite opens a record the coach already named. */}
            {coachPreview?.client_name ? null : (
              <TextField name="name" label={t("register.name")} required fullWidth margin="normal" autoComplete="name" />
            )}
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
            <LoadingButton
              type="submit"
              variant="contained"
              fullWidth
              size="large"
              sx={{ mt: 2.5, py: 1.3 }}
              loading={isLoading}
              disabled={!inviteCode.trim() || Boolean(previewError)}
            >
              {t("authShell.createAccount")}
            </LoadingButton>
          </Box>
        </>
      )}
    </AuthShell>
  );
}
