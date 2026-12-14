import { useLogin } from "@refinedev/core";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { currentSession, devAuth } from "../../lib/supabase";

/**
 * After the email-confirmation link lands on `…/login?confirmed=1`, sign the
 * user in from the session supabase-js read out of the URL instead of asking
 * for the password again. Returns whether a resume is running, and whether the
 * page was reached from a confirmation link at all (to show a notice when no
 * session came with it, e.g. the link was opened in another browser).
 */
export function useResumeAfterConfirm() {
  const [params] = useSearchParams();
  const confirmed = params.get("confirmed") === "1";
  const { mutate: login } = useLogin();
  const [resuming, setResuming] = useState(confirmed && !devAuth);

  useEffect(() => {
    if (!confirmed || devAuth) return;
    let cancelled = false;
    // supabase-js parses the URL asynchronously on first use; getSession waits for it.
    currentSession()
      .then((session) => {
        if (cancelled) return;
        if (!session) {
          setResuming(false);
          return;
        }
        login({ resume: true }, { onSettled: () => setResuming(false) });
      })
      .catch(() => {
        if (!cancelled) setResuming(false);
      });
    return () => {
      cancelled = true;
    };
  }, [confirmed, login]);

  return { resuming, confirmed };
}
