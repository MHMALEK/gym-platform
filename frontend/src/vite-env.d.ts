/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL: string;
  readonly VITE_DEV_AUTH: string;
  /** Local only: hub landing needs licensed assets that are not in git. */
  readonly VITE_USE_HUB_LANDING: string;
  /** Supabase project URL, e.g. https://<ref>.supabase.co */
  readonly VITE_SUPABASE_URL: string;
  /** Supabase anon (public) key. Safe in the browser; never use the service-role key here. */
  readonly VITE_SUPABASE_ANON_KEY: string;
  /** Set to "true" to allow a production build with VITE_DEV_AUTH=true (public demo only). */
  readonly VITE_ALLOW_DEV_AUTH: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
