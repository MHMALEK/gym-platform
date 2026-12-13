import LoadingButton from "@mui/lab/LoadingButton";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import CardHeader from "@mui/material/CardHeader";
import CircularProgress from "@mui/material/CircularProgress";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useForgotPassword, useUpdatePassword } from "@refinedev/core";
import { useEffect, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink } from "react-router-dom";

import { currentSession, getSupabase } from "../../lib/supabase";

export type AuthAudience = "coach" | "client";

const paths = (audience: AuthAudience) =>
  audience === "coach"
    ? { login: "/login", forgot: "/forgot-password" }
    : { login: "/client/login", forgot: "/client/forgot-password" };

const MIN_PASSWORD = 8;

function Shell({ title, subheader, children }: { title: string; subheader?: string; children: ReactNode }) {
  return (
    <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", padding: 24 }}>
      <Card sx={{ width: "min(420px, 100%)", borderRadius: 3, boxShadow: "none" }}>
        <CardHeader title={title} subheader={subheader} />
        <CardContent>{children}</CardContent>
      </Card>
    </div>
  );
}

export function ForgotPasswordPage({ audience }: { audience: AuthAudience }) {
  const { t } = useTranslation();
  const { mutate, isLoading } = useForgotPassword();
  const [sent, setSent] = useState(false);
  const p = paths(audience);

  return (
    <Shell title={t("passwordReset.forgotTitle")} subheader={t("passwordReset.forgotSubtitle")}>
      {sent ? (
        <Alert severity="success">{t("passwordReset.sent")}</Alert>
      ) : (
        <Box
          component="form"
          onSubmit={(e) => {
            e.preventDefault();
            const email = String(new FormData(e.currentTarget).get("email") ?? "");
            mutate({ email }, { onSuccess: (r) => r.success && setSent(true) });
          }}
        >
          <TextField
            name="email"
            label={t("login.email")}
            type="email"
            required
            fullWidth
            margin="normal"
            autoComplete="email"
          />
          <LoadingButton type="submit" variant="contained" fullWidth sx={{ mt: 2 }} loading={isLoading}>
            {t("passwordReset.sendLink")}
          </LoadingButton>
        </Box>
      )}
      <Typography variant="body2" sx={{ mt: 2, textAlign: "center" }}>
        <Link component={RouterLink} to={p.login}>
          {t("passwordReset.backToSignIn")}
        </Link>
      </Typography>
    </Shell>
  );
}

/** Landing page for the reset link. supabase-js reads the recovery session from the URL. */
export function ResetPasswordPage({ audience }: { audience: AuthAudience }) {
  const { t } = useTranslation();
  const { mutate, isLoading } = useUpdatePassword();
  const [state, setState] = useState<"checking" | "ready" | "invalid">("checking");
  const [mismatch, setMismatch] = useState(false);
  const p = paths(audience);

  useEffect(() => {
    let cancelled = false;
    const sb = getSupabase();
    const sub = sb?.auth.onAuthStateChange((event, session) => {
      if (!cancelled && session && (event === "PASSWORD_RECOVERY" || event === "SIGNED_IN")) setState("ready");
    });
    // Give supabase-js a moment to exchange the token in the URL.
    const timer = window.setTimeout(async () => {
      const session = await currentSession();
      if (!cancelled) setState((s) => (s === "ready" || session ? "ready" : "invalid"));
    }, 400);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      sub?.data.subscription.unsubscribe();
    };
  }, []);

  return (
    <Shell title={t("passwordReset.resetTitle")}>
      {state === "checking" && (
        <Box sx={{ display: "flex", justifyContent: "center", py: 3 }}>
          <CircularProgress size={28} />
        </Box>
      )}
      {state === "invalid" && (
        <>
          <Alert severity="warning">{t("passwordReset.invalidLink")}</Alert>
          <Typography variant="body2" sx={{ mt: 2, textAlign: "center" }}>
            <Link component={RouterLink} to={p.forgot}>
              {t("passwordReset.requestNew")}
            </Link>
          </Typography>
        </>
      )}
      {state === "ready" && (
        <Box
          component="form"
          onSubmit={(e) => {
            e.preventDefault();
            const fd = new FormData(e.currentTarget);
            const password = String(fd.get("password") ?? "");
            const confirm = String(fd.get("confirm") ?? "");
            setMismatch(password !== confirm);
            if (password !== confirm) return;
            mutate({ password });
          }}
        >
          <TextField
            name="password"
            label={t("passwordReset.newPassword")}
            type="password"
            required
            fullWidth
            margin="normal"
            autoComplete="new-password"
            inputProps={{ minLength: MIN_PASSWORD }}
            helperText={t("passwordReset.minLength", { count: MIN_PASSWORD })}
          />
          <TextField
            name="confirm"
            label={t("passwordReset.confirmPassword")}
            type="password"
            required
            fullWidth
            margin="normal"
            autoComplete="new-password"
            error={mismatch}
            helperText={mismatch ? t("passwordReset.mismatch") : undefined}
          />
          <LoadingButton type="submit" variant="contained" fullWidth sx={{ mt: 2 }} loading={isLoading}>
            {t("passwordReset.save")}
          </LoadingButton>
        </Box>
      )}
    </Shell>
  );
}
