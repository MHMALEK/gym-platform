import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import { useLogout } from "@refinedev/core";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink, Navigate, useSearchParams } from "react-router-dom";

import { AuthShell } from "../../components/auth/AuthShell";
import { registerPath } from "../../components/coachSite/siteLinks";
import { apiCoachPreview } from "../../lib/authApi";

/**
 * Sign-in and sign-up pages for someone who is already signed in: straight to their portal,
 * unless they opened an unused personal invite. That one is for another
 * profile, so landing in the current one would look like the link had worked.
 */
export function SignedInInvitePage() {
  const { t } = useTranslation();
  const { mutate: logout } = useLogout<{ redirectPath: string }>();
  const [params] = useSearchParams();
  const invite = params.get("invite")?.trim() ?? "";
  const [state, setState] = useState<"checking" | "personal" | "none">(invite ? "checking" : "none");

  useEffect(() => {
    if (!invite) return;
    let cancelled = false;
    apiCoachPreview(invite)
      .then((p) => !cancelled && setState(p.client_name ? "personal" : "none"))
      .catch(() => !cancelled && setState("none"));
    return () => {
      cancelled = true;
    };
  }, [invite]);

  if (state === "checking") return null;
  if (state === "none") return <Navigate to="/client" replace />;
  return (
    <AuthShell audience="client" title={t("clientAuth.registerTitle")}>
      <Stack spacing={1.5}>
        <Alert severity="warning">{t("clientAuth.otherProfile")}</Alert>
        <Button variant="contained" size="large" component={RouterLink} to="/client">
          {t("clientAuth.openMyPortal")}
        </Button>
        <Button size="large" onClick={() => logout({ redirectPath: registerPath(invite) })}>
          {t("clientAuth.useAnotherAccount")}
        </Button>
      </Stack>
    </AuthShell>
  );
}
