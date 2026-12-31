import { useLogin } from "@refinedev/core";
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { apiWhoami } from "../../lib/authApi";
import { GOOGLE_UNLINKED } from "../../lib/googleAuth";
import { currentSession, devAuth, requireSupabase } from "../../lib/supabase";

/**
 * Two flows land on the login page with a session in the URL: the email
 * confirmation link (`?confirmed=1`) and Google (`?google=login|signup`). Sign
 * the user in from the session supabase-js read out of the URL. Returns whether
 * a resume is running and which flow the visitor came from (to show a notice
 * when no session came with it, e.g. the link was opened in another browser or
 * the visitor cancelled on Google's page).
 */
export function useResumeSession(audience: "coach" | "client") {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const confirmed = params.get("confirmed") === "1";
  const google = params.get("google");
  const invite = params.get("invite") ?? "";
  const { mutate: login } = useLogin();
  const [resuming, setResuming] = useState((confirmed || Boolean(google)) && !devAuth);

  useEffect(() => {
    if (!(confirmed || google) || devAuth) return;
    let cancelled = false;

    const resume = async () => {
      // supabase-js parses the URL asynchronously on first use; getSession waits for it.
      const session = await currentSession();
      if (cancelled) return;
      if (!session) {
        setResuming(false);
        return;
      }
      // Only a sign-up page may create a profile for a new Google account.
      if (google && google !== "signup" && (await apiWhoami()).role === null) {
        if (cancelled) return;
        await requireSupabase().auth.signOut({ scope: "local" });
        const next = new URLSearchParams({ google: GOOGLE_UNLINKED });
        if (invite) next.set("invite", invite);
        navigate(`${audience === "client" ? "/client/register" : "/register"}?${next}`, { replace: true });
        return;
      }
      if (cancelled) return;
      login({ resume: true, invite_code: invite || undefined }, { onSettled: () => setResuming(false) });
    };

    resume().catch(() => {
      if (!cancelled) setResuming(false);
    });
    return () => {
      cancelled = true;
    };
  }, [audience, confirmed, google, invite, login, navigate]);

  return { resuming, confirmed, google: Boolean(google) };
}
