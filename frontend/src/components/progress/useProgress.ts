import { useCallback, useEffect, useState } from "react";

import { apiProgress, type ClientProgress } from "../../lib/progressApi";

/** Reload keeps the current data on screen; `failed` is only for a first load that never succeeded. */
export function useProgress(source: string) {
  const [data, setData] = useState<ClientProgress | null>(null);
  const [failed, setFailed] = useState(false);

  const reload = useCallback(async () => {
    setFailed(false);
    try {
      setData(await apiProgress(source));
    } catch {
      setFailed(true);
    }
  }, [source]);

  useEffect(() => {
    void reload();
  }, [reload]);

  return { data, failed: failed && !data, reload };
}
