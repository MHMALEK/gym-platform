import DOMPurify from "dompurify";

const EMBED_PREFIXES = [
  "https://www.youtube.com/embed/",
  "https://www.youtube-nocookie.com/embed/",
  "https://player.vimeo.com/video/",
];

let hooked = false;

function ensureHooks() {
  if (hooked) return;
  hooked = true;
  DOMPurify.addHook("afterSanitizeAttributes", (node) => {
    if (node.tagName === "IFRAME") {
      const src = node.getAttribute("src") ?? "";
      if (!EMBED_PREFIXES.some((p) => src.startsWith(p))) node.remove();
      return;
    }
    if (node.tagName === "A" && node.getAttribute("target")) {
      node.setAttribute("target", "_blank");
      node.setAttribute("rel", "noopener noreferrer");
    }
  });
}

/** Coach rich text for display: formatting, links and YouTube/Vimeo embeds only. */
export function safeHtml(html: string | null | undefined): string {
  if (!html) return "";
  ensureHooks();
  return DOMPurify.sanitize(html, {
    ADD_TAGS: ["iframe"],
    ADD_ATTR: ["allowfullscreen", "frameborder", "target"],
    FORBID_TAGS: ["img", "style", "form", "input", "button"],
    FORBID_ATTR: ["style", "srcdoc"],
  });
}
