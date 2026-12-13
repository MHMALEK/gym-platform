import InstagramIcon from "@mui/icons-material/Instagram";
import MailOutlineIcon from "@mui/icons-material/MailOutline";
import PhoneIcon from "@mui/icons-material/Phone";
import WhatsAppIcon from "@mui/icons-material/WhatsApp";
import Avatar from "@mui/material/Avatar";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Container from "@mui/material/Container";
import CssBaseline from "@mui/material/CssBaseline";
import Stack from "@mui/material/Stack";
import { alpha, createTheme, ThemeProvider } from "@mui/material/styles";
import Typography from "@mui/material/Typography";
import type { MouseEvent, ReactNode } from "react";
import { useMemo } from "react";

import type { CoachPublicSiteRead } from "../../lib/coachSiteApi";
import { mediaSrc } from "../../lib/exerciseMediaApi";
import { brandColor, registerPath } from "./siteLinks";

function instagramUrl(v: string): string {
  const s = v.trim();
  if (/^https?:\/\//i.test(s)) return s;
  return `https://instagram.com/${s.replace(/^@/, "")}`;
}

function whatsappUrl(v: string): string {
  return `https://wa.me/${v.replace(/[^\d]/g, "")}`;
}

function initials(name: string): string {
  return (
    name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((w) => w[0]!.toUpperCase())
      .join("") || "C"
  );
}

type Props = {
  site: CoachPublicSiteRead;
  /** In the editor preview, links do not navigate away from unsaved edits. */
  preview?: boolean;
};

/** The coach's one-page public site. Self-contained: no external template assets. */
export function CoachSiteView({ site, preview = false }: Props) {
  const color = brandColor(site.primary_color);
  const theme = useMemo(
    () =>
      createTheme({
        palette: { mode: "light", primary: { main: color }, background: { default: "#ffffff" } },
        shape: { borderRadius: 12 },
        typography: { fontFamily: "Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif" },
        components: { MuiButton: { styleOverrides: { root: { textTransform: "none", fontWeight: 700 } } } },
      }),
    [color],
  );

  const c = site.content;
  const cta = c.hero.cta_label.trim() || "Become a client";
  const headline = c.hero.headline.trim() || site.name;
  const sub = c.hero.subheadline.trim() || site.tagline || "";
  const services = c.services.filter((s) => s.title.trim() || s.description.trim());
  const logo = site.logo_url ? mediaSrc(site.logo_url) : null;
  const heroImage = c.hero.hero_image_url ? mediaSrc(c.hero.hero_image_url) : null;
  const aboutImage = c.about.image_url ? mediaSrc(c.about.image_url) : null;
  const signUp = registerPath(site.invite_code);

  const block = preview ? (e: MouseEvent) => e.preventDefault() : undefined;
  const linkProps = (href: string, external = false) =>
    preview
      ? { href, onClick: block }
      : external
        ? { href, target: "_blank", rel: "noopener noreferrer" }
        : { href };

  const contacts: { icon: ReactNode; label: string; href: string; external?: boolean }[] = [];
  if (c.contact.email.trim()) contacts.push({ icon: <MailOutlineIcon />, label: c.contact.email, href: `mailto:${c.contact.email.trim()}` });
  if (c.contact.phone.trim()) contacts.push({ icon: <PhoneIcon />, label: c.contact.phone, href: `tel:${c.contact.phone.replace(/\s+/g, "")}` });
  if (c.contact.whatsapp.trim()) contacts.push({ icon: <WhatsAppIcon />, label: c.contact.whatsapp, href: whatsappUrl(c.contact.whatsapp), external: true });
  if (c.contact.instagram.trim()) contacts.push({ icon: <InstagramIcon />, label: c.contact.instagram, href: instagramUrl(c.contact.instagram), external: true });

  const ctaButton = (size: "medium" | "large", variant: "contained" | "outlined" = "contained", light = false) => (
    <Button
      variant={variant}
      size={size}
      {...linkProps(signUp)}
      sx={{
        borderRadius: 99,
        px: size === "large" ? 4 : 2.5,
        py: size === "large" ? 1.4 : undefined,
        ...(light ? { bgcolor: "#fff", color, "&:hover": { bgcolor: alpha("#fff", 0.9) } } : {}),
      }}
    >
      {cta}
    </Button>
  );

  return (
    <ThemeProvider theme={theme}>
      {!preview && <CssBaseline />}
      <Box sx={{ bgcolor: "#fff", color: "#111827", minHeight: preview ? undefined : "100vh" }}>
        {/* Header */}
        <Box component="header" sx={{ borderBottom: "1px solid", borderColor: alpha("#111827", 0.08) }}>
          <Container maxWidth="lg" sx={{ py: 1.5, display: "flex", alignItems: "center", gap: 1.5 }}>
            {logo ? (
              <Box component="img" src={logo} alt={site.name} sx={{ height: 40, maxWidth: 160, objectFit: "contain" }} />
            ) : (
              <Avatar sx={{ bgcolor: color, width: 40, height: 40, fontWeight: 700 }}>{initials(site.name)}</Avatar>
            )}
            <Typography fontWeight={800} sx={{ flex: 1 }} noWrap>
              {site.name}
            </Typography>
            {ctaButton("medium")}
          </Container>
        </Box>

        {/* Hero */}
        <Box
          sx={{
            position: "relative",
            color: "#fff",
            py: { xs: 9, md: 14 },
            background: heroImage
              ? `linear-gradient(${alpha("#000", 0.55)}, ${alpha("#000", 0.55)}), url("${heroImage}") center/cover`
              : `linear-gradient(135deg, ${color} 0%, ${alpha(color, 0.75)} 55%, #111827 140%)`,
          }}
        >
          <Container maxWidth="md" sx={{ textAlign: "center" }}>
            <Typography component="h1" sx={{ fontSize: { xs: 36, md: 56 }, fontWeight: 800, lineHeight: 1.08, mb: 2 }}>
              {headline}
            </Typography>
            {sub ? (
              <Typography sx={{ fontSize: { xs: 17, md: 20 }, opacity: 0.9, maxWidth: 640, mx: "auto", mb: 4 }}>{sub}</Typography>
            ) : null}
            {ctaButton("large", "contained", true)}
          </Container>
        </Box>

        {/* Services */}
        {services.length ? (
          <Container maxWidth="lg" sx={{ py: { xs: 7, md: 10 } }}>
            <Typography component="h2" variant="h4" fontWeight={800} textAlign="center" sx={{ mb: 5 }}>
              Services
            </Typography>
            <Box sx={{ display: "grid", gap: 3, gridTemplateColumns: { xs: "1fr", md: `repeat(${Math.min(services.length, 3)}, 1fr)` } }}>
              {services.map((s, i) => (
                <Box key={i} sx={{ p: 3, borderRadius: 3, border: "1px solid", borderColor: alpha("#111827", 0.08), bgcolor: alpha(color, 0.04) }}>
                  <Avatar sx={{ bgcolor: color, width: 44, height: 44, fontWeight: 700, mb: 2 }}>{String(i + 1).padStart(2, "0")}</Avatar>
                  <Typography variant="h6" fontWeight={700} sx={{ mb: 1 }}>
                    {s.title}
                  </Typography>
                  <Typography color="text.secondary">{s.description}</Typography>
                </Box>
              ))}
            </Box>
          </Container>
        ) : null}

        {/* About */}
        {c.about.title.trim() || c.about.body.trim() ? (
          <Box sx={{ bgcolor: "#f9fafb", py: { xs: 7, md: 10 } }}>
            <Container maxWidth="lg">
              <Stack direction={{ xs: "column", md: "row" }} spacing={6} alignItems="center" justifyContent="center">
                {aboutImage ? (
                  <Box component="img" src={aboutImage} alt={c.about.title} sx={{ width: { xs: "100%", md: 420 }, borderRadius: 4, objectFit: "cover", aspectRatio: "4 / 5", flexShrink: 0 }} />
                ) : null}
                <Box sx={{ maxWidth: 680, textAlign: aboutImage ? "start" : "center" }}>
                  <Typography variant="overline" sx={{ color, fontWeight: 800, letterSpacing: 1.5 }}>
                    About
                  </Typography>
                  <Typography component="h2" variant="h4" fontWeight={800} sx={{ mb: 2 }}>
                    {c.about.title}
                  </Typography>
                  <Typography sx={{ fontSize: 18, color: "text.secondary", whiteSpace: "pre-wrap", lineHeight: 1.7 }}>{c.about.body}</Typography>
                </Box>
              </Stack>
            </Container>
          </Box>
        ) : null}

        {/* Contact + final CTA */}
        <Box sx={{ bgcolor: "#111827", color: "#fff", py: { xs: 7, md: 10 } }}>
          <Container maxWidth="md" sx={{ textAlign: "center" }}>
            <Typography component="h2" variant="h4" fontWeight={800} sx={{ mb: 1.5 }}>
              Ready to start?
            </Typography>
            <Typography sx={{ opacity: 0.75, mb: 4 }}>Sign up with {site.name} and get your plan in the app.</Typography>
            <Box sx={{ mb: contacts.length ? 4 : 0 }}>
              <Button variant="contained" size="large" {...linkProps(signUp)} sx={{ borderRadius: 99, px: 4, py: 1.4 }}>
                {cta}
              </Button>
            </Box>
            {contacts.length ? (
              <Stack direction="row" spacing={1} justifyContent="center" flexWrap="wrap" useFlexGap>
                {contacts.map((ct) => (
                  <Button
                    key={ct.href}
                    startIcon={ct.icon}
                    {...linkProps(ct.href, ct.external)}
                    sx={{ color: "#fff", bgcolor: alpha("#fff", 0.08), borderRadius: 99, px: 2, "&:hover": { bgcolor: alpha("#fff", 0.16) } }}
                  >
                    {ct.label}
                  </Button>
                ))}
              </Stack>
            ) : null}
          </Container>
        </Box>

        <Box component="footer" sx={{ py: 3, textAlign: "center", color: "text.secondary", fontSize: 13 }}>
          © {new Date().getFullYear()} {site.name} · Powered by Gym Coach
        </Box>
      </Box>
    </ThemeProvider>
  );
}
