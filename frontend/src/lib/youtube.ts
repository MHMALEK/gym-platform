/** Embed URL for a single YouTube video; null for search pages, channels and other links. */
export function youtubeEmbedUrl(url: string): string | null {
  try {
    const u = new URL(url);
    if (u.hostname.includes("youtu.be")) {
      const id = u.pathname.replace("/", "");
      return id ? `https://www.youtube.com/embed/${id}` : null;
    }
    if (u.hostname.includes("youtube.com")) {
      const parts = u.pathname.split("/").filter(Boolean);
      const id =
        u.pathname === "/watch"
          ? u.searchParams.get("v")
          : parts[0] === "embed" || parts[0] === "shorts" || parts[0] === "live"
            ? parts[1]
            : null;
      return id ? `https://www.youtube.com/embed/${id}` : null;
    }
  } catch {
    return null;
  }
  return null;
}
