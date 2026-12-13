const FALLBACK_COLOR = "#2563eb";

export function brandColor(color: string | null | undefined): string {
  const c = color?.trim();
  return c && /^#[0-9A-Fa-f]{6}$/.test(c) ? c : FALLBACK_COLOR;
}

export function registerPath(inviteCode: string): string {
  return `/client/register?invite=${encodeURIComponent(inviteCode)}`;
}
