import ContentCopyIcon from "@mui/icons-material/ContentCopy";
import DownloadIcon from "@mui/icons-material/Download";
import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import PrintIcon from "@mui/icons-material/Print";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import InputAdornment from "@mui/material/InputAdornment";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import QRCode from "qrcode";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { mediaSrc } from "../../lib/exerciseMediaApi";
import { useAppMessage } from "../../lib/useAppMessage";
import { brandColor, registerPath } from "./siteLinks";

type Props = {
  slug: string | null;
  published: boolean;
  name: string;
  tagline: string | null;
  primaryColor: string | null;
  logoUrl: string | null;
  inviteCode: string;
};

/** Use the brand color for the QR only when it is dark enough to scan reliably on white. */
function qrDarkColor(hex: string): string {
  const n = parseInt(hex.slice(1), 16);
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => {
    const s = v / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  const luminance = 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
  return luminance < 0.18 ? hex : "#111827";
}

function download(href: string, filename: string) {
  const a = document.createElement("a");
  a.href = href;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

/** Clipboard API first; the textarea fallback covers non-secure origins and older browsers. */
async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.cssText = "position:fixed;top:0;left:0;opacity:0";
    document.body.appendChild(ta);
    ta.select();
    let ok: boolean;
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    ta.remove();
    return ok;
  }
}

function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch]!);
}

export function SharePanel({ slug, published, name, tagline, primaryColor, logoUrl, inviteCode }: Props) {
  const { t } = useTranslation();
  const message = useAppMessage();
  const origin = window.location.origin;
  const pageUrl = slug ? `${origin}/c/${slug}` : "";
  const signUpUrl = inviteCode ? `${origin}${registerPath(inviteCode)}` : "";
  const color = brandColor(primaryColor);
  const qrColor = qrDarkColor(color);
  const [qrPng, setQrPng] = useState("");
  const [qrSvg, setQrSvg] = useState("");

  useEffect(() => {
    if (!pageUrl) {
      setQrPng("");
      setQrSvg("");
      return;
    }
    const opts = { errorCorrectionLevel: "M" as const, margin: 2, color: { dark: qrColor, light: "#ffffff" } };
    let cancelled = false;
    void Promise.all([QRCode.toDataURL(pageUrl, { ...opts, width: 1024 }), QRCode.toString(pageUrl, { ...opts, type: "svg" })]).then(
      ([png, svg]) => {
        if (cancelled) return;
        setQrPng(png);
        setQrSvg(svg);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [pageUrl, qrColor]);

  const copy = async (text: string) => {
    if (await copyText(text)) message.success(t("coachSite.share.copied"));
    else message.error(t("coachSite.share.copyFailed"));
  };

  const fileBase = `${slug || "coach"}-qr`;

  const printCard = () => {
    if (!qrSvg) return;
    const logo = logoUrl ? `<img class="logo" src="${escapeHtml(mediaSrc(logoUrl))}" alt="" />` : "";
    const html = `<!doctype html><html><head><meta charset="utf-8"><title>${escapeHtml(name)}</title>
<style>
  @page { size: A6; margin: 0; }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  .card { width: 105mm; height: 148mm; padding: 10mm 9mm; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; border-top: 6mm solid ${color}; }
  .logo { max-height: 16mm; max-width: 60mm; object-fit: contain; margin-bottom: 3mm; }
  h1 { font-size: 17pt; margin: 0 0 1.5mm; }
  p.tag { font-size: 9.5pt; color: #4b5563; margin: 0 0 5mm; }
  .qr svg { width: 62mm; height: 62mm; display: block; }
  .scan { font-weight: 700; font-size: 12pt; color: ${color}; margin: 4mm 0 1.5mm; }
  .url { font-size: 8.5pt; color: #374151; word-break: break-all; }
</style></head><body><div class="card">${logo}<h1>${escapeHtml(name)}</h1>
${tagline ? `<p class="tag">${escapeHtml(tagline)}</p>` : `<p class="tag"></p>`}
<div class="qr">${qrSvg}</div><div class="scan">${escapeHtml(t("coachSite.share.cardScan"))}</div>
<div class="url">${escapeHtml(pageUrl.replace(/^https?:\/\//, ""))}</div></div></body></html>`;

    const frame = document.createElement("iframe");
    frame.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden";
    document.body.appendChild(frame);
    const doc = frame.contentDocument!;
    doc.open();
    doc.write(html);
    doc.close();
    const go = () => {
      frame.contentWindow?.focus();
      frame.contentWindow?.print();
      setTimeout(() => frame.remove(), 1000);
    };
    const img = doc.querySelector("img");
    if (img && !img.complete) {
      img.onload = go;
      img.onerror = go;
    } else {
      setTimeout(go, 50);
    }
  };

  if (!slug) {
    return <Alert severity="info">{t("coachSite.share.needSlug")}</Alert>;
  }

  const copyField = (label: string, value: string, help?: string) => (
    <TextField
      label={label}
      value={value}
      size="small"
      fullWidth
      helperText={help}
      slotProps={{
        input: {
          readOnly: true,
          endAdornment: (
            <InputAdornment position="end">
              <Tooltip title={t("coachSite.share.copy")}>
                <IconButton edge="end" onClick={() => void copy(value)} aria-label={t("coachSite.share.copy")}>
                  <ContentCopyIcon fontSize="small" />
                </IconButton>
              </Tooltip>
            </InputAdornment>
          ),
        },
      }}
    />
  );

  return (
    <Stack spacing={2}>
      {!published ? <Alert severity="warning">{t("coachSite.share.notPublished")}</Alert> : null}
      <Stack direction={{ xs: "column", sm: "row" }} spacing={3} alignItems={{ xs: "stretch", sm: "flex-start" }}>
        <Box
          sx={{ width: 168, height: 168, flexShrink: 0, alignSelf: "center", border: "1px solid", borderColor: "divider", borderRadius: 2, bgcolor: "#fff", p: 1 }}
        >
          {qrPng ? <Box component="img" src={qrPng} alt={t("coachSite.share.qrAlt")} sx={{ width: "100%", height: "100%", display: "block" }} /> : null}
        </Box>
        <Stack spacing={2} sx={{ flex: 1, minWidth: 0 }}>
          {copyField(t("coachSite.share.pageLink"), pageUrl)}
          {signUpUrl ? copyField(t("coachSite.share.signUpLink"), signUpUrl, t("coachSite.share.signUpHelp")) : null}
          <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
            <Button size="small" variant="outlined" startIcon={<DownloadIcon />} disabled={!qrPng} onClick={() => download(qrPng, `${fileBase}.png`)} sx={{ textTransform: "none" }}>
              PNG
            </Button>
            <Button
              size="small"
              variant="outlined"
              startIcon={<DownloadIcon />}
              disabled={!qrSvg}
              onClick={() => download(URL.createObjectURL(new Blob([qrSvg], { type: "image/svg+xml" })), `${fileBase}.svg`)}
              sx={{ textTransform: "none" }}
            >
              SVG
            </Button>
            <Button size="small" variant="outlined" startIcon={<PrintIcon />} disabled={!qrSvg} onClick={printCard} sx={{ textTransform: "none" }}>
              {t("coachSite.share.printCard")}
            </Button>
            <Button size="small" startIcon={<OpenInNewIcon />} href={pageUrl} target="_blank" rel="noopener noreferrer" disabled={!published} sx={{ textTransform: "none" }}>
              {t("coachSite.share.open")}
            </Button>
          </Stack>
          <Typography variant="caption" color="text.secondary">
            {t("coachSite.share.qrHelp")}
          </Typography>
        </Stack>
      </Stack>
    </Stack>
  );
}
