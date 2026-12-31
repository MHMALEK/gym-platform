import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Container from "@mui/material/Container";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { alpha, useTheme } from "@mui/material/styles";
import { ArrowRight, Bot, Check, Globe, QrCode, UserPlus, Wallet, Wand2 } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink } from "react-router-dom";

import { BrandMark } from "../../components/BrandMark";
import { BrowserFrame, PhoneFrame } from "../../components/marketing/DeviceFrames";
import { LanguageSwitcher } from "../../components/LanguageSwitcher";
import { ThemeSwitcher } from "../../components/ThemeSwitcher";
import { getUserRole } from "../../lib/authApi";
import { coachBrand, coachBrandLight } from "../../theme/brand";
import { useThemeMode } from "../../theme/ThemeModeContext";

type Pillar = {
  id: string;
  icon: ReactNode;
  titleKey: string;
  descKey: string;
  bullets: string[];
  accent: string;
};

const PILLARS: Pillar[] = [
  {
    id: "ai",
    icon: <Bot size={26} strokeWidth={2} />,
    titleKey: "landing.pillars.ai.title",
    descKey: "landing.pillars.ai.desc",
    bullets: ["landing.pillars.ai.b1", "landing.pillars.ai.b2", "landing.pillars.ai.b3"],
    accent: "#818cf8",
  },
  {
    id: "finance",
    icon: <Wallet size={26} strokeWidth={2} />,
    titleKey: "landing.pillars.finance.title",
    descKey: "landing.pillars.finance.desc",
    bullets: ["landing.pillars.finance.b1", "landing.pillars.finance.b2", "landing.pillars.finance.b3"],
    accent: "#38bdf8",
  },
  {
    id: "programs",
    icon: <Wand2 size={26} strokeWidth={2} />,
    titleKey: "landing.pillars.programs.title",
    descKey: "landing.pillars.programs.desc",
    bullets: ["landing.pillars.programs.b1", "landing.pillars.programs.b2", "landing.pillars.programs.b3"],
    accent: "#f59e0b",
  },
];

function PillarCard({ pillar, t, isDark }: { pillar: Pillar; t: (k: string) => string; isDark: boolean }) {
  return (
    <Box
      id={pillar.id}
      sx={{
        p: { xs: 2.5, md: 3 },
        height: "100%",
        borderRadius: 3,
        border: 1,
        borderColor: "divider",
        bgcolor: isDark ? alpha("#fff", 0.03) : alpha("#fff", 0.85),
        backdropFilter: "blur(12px)",
        transition: "border-color 0.2s ease, box-shadow 0.2s ease",
        "&:hover": {
          borderColor: alpha(pillar.accent, 0.5),
          boxShadow: `0 16px 48px -20px ${alpha(pillar.accent, 0.35)}`,
        },
      }}
    >
      <Box
        sx={{
          width: 52,
          height: 52,
          borderRadius: 2.5,
          display: "grid",
          placeItems: "center",
          mb: 2,
          color: pillar.accent,
          bgcolor: alpha(pillar.accent, isDark ? 0.16 : 0.12),
        }}
      >
        {pillar.icon}
      </Box>
      <Typography variant="h6" fontWeight={800} letterSpacing="-0.02em" gutterBottom>
        {t(pillar.titleKey)}
      </Typography>
      <Typography variant="body2" color="text.secondary" sx={{ lineHeight: 1.7, mb: 2 }}>
        {t(pillar.descKey)}
      </Typography>
      <Stack spacing={1}>
        {pillar.bullets.map((key) => (
          <Stack key={key} direction="row" spacing={1} alignItems="flex-start">
            <Box sx={{ width: 6, height: 6, borderRadius: "50%", bgcolor: pillar.accent, mt: 0.85, flexShrink: 0 }} />
            <Typography variant="body2" color="text.secondary" sx={{ lineHeight: 1.55 }}>
              {t(key)}
            </Typography>
          </Stack>
        ))}
      </Stack>
    </Box>
  );
}

const prefersReducedMotion = () =>
  typeof window !== "undefined" && Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);

/** Fades and lifts its children in once they scroll into view. Static when reduced motion is requested. */
function Reveal({ children, delay = 0, y = 28 }: { children: ReactNode; delay?: number; y?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (prefersReducedMotion() || typeof IntersectionObserver === "undefined") {
      setShown(true);
      return;
    }
    const io = new IntersectionObserver(
      ([entry]) => {
        if (entry?.isIntersecting) {
          setShown(true);
          io.disconnect();
        }
      },
      { rootMargin: "0px 0px -8% 0px", threshold: 0.1 },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return (
    <Box
      ref={ref}
      sx={{
        opacity: shown ? 1 : 0,
        transform: shown ? "none" : `translateY(${y}px)`,
        transition: `opacity 0.7s ease ${delay}ms, transform 0.8s cubic-bezier(0.2, 0.7, 0.2, 1) ${delay}ms`,
        "@media (prefers-reduced-motion: reduce)": { opacity: 1, transform: "none", transition: "none" },
      }}
    >
      {children}
    </Box>
  );
}

function SectionHeading({ eyebrow, title, subtitle, center }: { eyebrow: string; title: string; subtitle?: string; center?: boolean }) {
  return (
    <Box sx={{ textAlign: center ? "center" : "start", maxWidth: center ? 720 : 560, mx: center ? "auto" : 0, mb: center ? 6 : 0 }}>
      <Typography variant="overline" color="primary.main" fontWeight={700} letterSpacing="0.12em">
        {eyebrow}
      </Typography>
      <Typography variant="h3" component="h2" fontWeight={800} letterSpacing="-0.03em" sx={{ mt: 1, mb: 1.5, fontSize: { xs: "1.9rem", md: "2.5rem" }, lineHeight: 1.15 }}>
        {title}
      </Typography>
      {subtitle ? (
        <Typography color="text.secondary" sx={{ lineHeight: 1.75, fontSize: { md: "1.08rem" } }}>
          {subtitle}
        </Typography>
      ) : null}
    </Box>
  );
}

function CheckList({ items }: { items: string[] }) {
  return (
    <Stack spacing={1.25} sx={{ mt: 2.5 }}>
      {items.map((item) => (
        <Stack key={item} direction="row" spacing={1.25} alignItems="flex-start">
          <Box sx={{ mt: 0.3, width: 20, height: 20, borderRadius: "50%", display: "grid", placeItems: "center", bgcolor: (th) => alpha(th.palette.primary.main, 0.15), color: "primary.main", flexShrink: 0 }}>
            <Check size={13} strokeWidth={3} />
          </Box>
          <Typography color="text.secondary" sx={{ lineHeight: 1.6 }}>
            {item}
          </Typography>
        </Stack>
      ))}
    </Stack>
  );
}

type Showcase = { id: string; img: string; key: string };
const SHOWCASES: Showcase[] = [
  { id: "finance", img: "/landing/coach-invoices.webp", key: "finance" },
  { id: "programs", img: "/landing/coach-client.webp", key: "programs" },
  { id: "messages", img: "/landing/coach-messages.webp", key: "messages" },
];

const CLIENT_SCREENS = [
  { img: "/landing/client-home.webp", key: "home" },
  { img: "/landing/client-workout.webp", key: "workout" },
  { img: "/landing/client-messages.webp", key: "messages" },
];

const STEPS = [
  { icon: <UserPlus size={22} />, key: "s1" },
  { icon: <Globe size={22} />, key: "s2" },
  { icon: <QrCode size={22} />, key: "s3" },
];

export function LandingPage() {
  const { t } = useTranslation();
  const theme = useTheme();
  const { mode } = useThemeMode();
  const isDark = mode === "dark";
  const brand = isDark ? coachBrand : coachBrandLight;
  const list = (prefix: string) => [1, 2, 3].map((n) => t(`${prefix}.b${n}`));

  const isCoachLoggedIn =
    typeof window !== "undefined" &&
    Boolean(localStorage.getItem("access_token")) &&
    getUserRole() === "coach";

  const glow = (c: string, a: number) => alpha(c, isDark ? a : a * 0.8);
  const heroBg = `
    radial-gradient(ellipse 70% 55% at 15% -10%, ${glow("#818cf8", 0.22)} 0%, transparent 60%),
    radial-gradient(ellipse 55% 45% at 95% 0%, ${glow(theme.palette.primary.main, 0.2)} 0%, transparent 55%)
  `;
  const band = isDark ? alpha("#fff", 0.025) : alpha("#0f172a", 0.025);

  return (
    <Box
      sx={{
        minHeight: "100vh",
        bgcolor: "background.default",
        color: "text.primary",
        overflowX: "hidden",
        "@keyframes landingRise": { from: { opacity: 0, transform: "translateY(18px)" }, to: { opacity: 1, transform: "none" } },
        "@keyframes landingFloat": { "0%, 100%": { transform: "translateY(0)" }, "50%": { transform: "translateY(-10px)" } },
        "@media (prefers-reduced-motion: reduce)": { "& *": { animation: "none !important" } },
      }}
    >
      <Box
        component="header"
        sx={{
          position: "sticky",
          top: 0,
          zIndex: 20,
          borderBottom: 1,
          borderColor: alpha(brand.border, 0.8),
          bgcolor: isDark ? alpha(coachBrand.layoutBg, 0.8) : alpha("#fff", 0.82),
          backdropFilter: "blur(16px)",
        }}
      >
        <Container maxWidth="lg">
          <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ py: 1.25, gap: 1 }}>
            <Stack direction="row" alignItems="center" spacing={1.25} component={RouterLink} to="/" sx={{ textDecoration: "none", color: "inherit", minWidth: 0 }}>
              <BrandMark size={32} contrast={isDark ? coachBrand.layoutBg : "#fff"} />
              <Typography fontWeight={800} letterSpacing="-0.02em" noWrap sx={{ display: { xs: "none", sm: "block" } }}>
                {t("app.title")}
              </Typography>
            </Stack>
            <Stack direction="row" alignItems="center" spacing={{ xs: 0.25, sm: 0.75 }}>
              <Button component="a" href="#features" size="small" color="inherit" sx={{ display: { xs: "none", md: "inline-flex" } }}>
                {t("landing.navFeatures")}
              </Button>
              <Button component="a" href="#clients" size="small" color="inherit" sx={{ display: { xs: "none", md: "inline-flex" } }}>
                {t("landing.navClients")}
              </Button>
              <Button component="a" href="#how" size="small" color="inherit" sx={{ display: { xs: "none", md: "inline-flex" } }}>
                {t("landing.navHow")}
              </Button>
              <ThemeSwitcher />
              <LanguageSwitcher />
              {isCoachLoggedIn ? (
                <Button component={RouterLink} to="/desk" size="small" variant="contained">
                  {t("landing.navDashboard")}
                </Button>
              ) : (
                <>
                  <Button component={RouterLink} to="/login" size="small" color="inherit">
                    {t("landing.navSignIn")}
                  </Button>
                  <Button component={RouterLink} to="/register" size="small" variant="contained" sx={{ whiteSpace: "nowrap" }}>
                    {t("landing.navStartFree")}
                  </Button>
                </>
              )}
            </Stack>
          </Stack>
        </Container>
      </Box>

      {/* Hero */}
      <Box sx={{ background: heroBg, pt: { xs: 6, md: 10 }, pb: { xs: 8, md: 12 } }}>
        <Container maxWidth="lg">
          <Box sx={{ textAlign: "center", maxWidth: 820, mx: "auto", animation: "landingRise 0.8s cubic-bezier(0.2,0.7,0.2,1) both" }}>
            <Box
              sx={{
                display: "inline-flex",
                alignItems: "center",
                gap: 1,
                px: 1.5,
                py: 0.5,
                mb: 2.5,
                borderRadius: 99,
                border: 1,
                borderColor: (th) => alpha(th.palette.primary.main, 0.35),
                bgcolor: (th) => alpha(th.palette.primary.main, 0.08),
                color: "primary.main",
                fontSize: 13,
                fontWeight: 700,
              }}
            >
              {t("landing.eyebrow")}
            </Box>
            <Typography
              variant="h2"
              component="h1"
              sx={{ fontWeight: 800, letterSpacing: "-0.04em", lineHeight: 1.05, fontSize: { xs: "2.4rem", sm: "3.2rem", md: "4rem" }, mb: 2.5 }}
            >
              {t("landing.heroTitle")}
            </Typography>
            <Typography color="text.secondary" sx={{ fontSize: { xs: "1.05rem", md: "1.25rem" }, lineHeight: 1.65, mb: 4, maxWidth: 640, mx: "auto" }}>
              {t("landing.heroSubtitle")}
            </Typography>
            <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} justifyContent="center">
              <Button component={RouterLink} to="/register" variant="contained" size="large" endIcon={<ArrowRight size={18} style={theme.direction === "rtl" ? { transform: "scaleX(-1)" } : undefined} />} sx={{ px: 3.5, py: 1.4, borderRadius: 2.5, fontWeight: 700 }}>
                {t("landing.ctaStart")}
              </Button>
              <Button component={RouterLink} to="/login" variant="outlined" size="large" sx={{ px: 3.5, py: 1.4, borderRadius: 2.5, fontWeight: 700 }}>
                {t("landing.ctaCoach")}
              </Button>
            </Stack>
            <Stack direction="row" justifyContent="center" flexWrap="wrap" sx={{ mt: 3, columnGap: 3, rowGap: 1 }}>
              {[1, 2, 3].map((n) => (
                <Stack key={n} direction="row" spacing={0.75} alignItems="center">
                  <Check size={16} color={theme.palette.primary.main} strokeWidth={3} />
                  <Typography variant="body2" color="text.secondary">
                    {t(`landing.heroPoint${n}`)}
                  </Typography>
                </Stack>
              ))}
            </Stack>
            <Typography variant="body2" color="text.secondary" sx={{ mt: 2.5 }}>
              {t("landing.heroClientHint")}{" "}
              <Box component={RouterLink} to="/client/login" sx={{ color: "primary.main", fontWeight: 700, textDecoration: "none", "&:hover": { textDecoration: "underline" } }}>
                {t("landing.heroClientLink")}
              </Box>
            </Typography>
          </Box>

          <Box sx={{ position: "relative", mt: { xs: 6, md: 8 }, mx: "auto", maxWidth: 1040, pb: { xs: 0, md: 4 } }}>
            <Box sx={{ animation: "landingRise 1s 0.15s cubic-bezier(0.2,0.7,0.2,1) both" }}>
              <BrowserFrame src="/landing/coach-desk.webp" alt={t("landing.alt.desk")} eager />
            </Box>
            <Box
              sx={{
                display: { xs: "none", sm: "block" },
                position: "absolute",
                insetInlineEnd: { sm: -12, md: -36 },
                bottom: { sm: -36, md: -40 },
                width: { sm: 170, md: 220 },
                animation: "landingRise 1s 0.35s cubic-bezier(0.2,0.7,0.2,1) both, landingFloat 7s 1.4s ease-in-out infinite",
              }}
            >
              <PhoneFrame src="/landing/client-workout.webp" alt={t("landing.alt.clientWorkout")} width={{ sm: 170, md: 220 }} eager />
            </Box>
          </Box>
        </Container>
      </Box>

      {/* Showcases */}
      <Box id="features" sx={{ py: { xs: 8, md: 12 } }}>
        <Container maxWidth="lg">
          <Reveal>
            <SectionHeading center eyebrow={t("landing.featuresEyebrow")} title={t("landing.featuresTitle")} subtitle={t("landing.featuresSubtitle")} />
          </Reveal>
          <Stack spacing={{ xs: 10, md: 14 }}>
            {SHOWCASES.map((s, i) => (
              <Box
                key={s.id}
                id={s.id}
                sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "0.85fr 1.15fr" }, gap: { xs: 4, md: 7 }, alignItems: "center" }}
              >
                <Box sx={{ order: { md: i % 2 ? 2 : 1 } }}>
                  <Reveal>
                    <SectionHeading eyebrow={t(`landing.showcase.${s.key}.eyebrow`)} title={t(`landing.showcase.${s.key}.title`)} subtitle={t(`landing.showcase.${s.key}.desc`)} />
                    <CheckList items={list(`landing.showcase.${s.key}`)} />
                  </Reveal>
                </Box>
                <Box sx={{ order: { md: i % 2 ? 1 : 2 } }}>
                  <Reveal delay={120} y={40}>
                    <BrowserFrame src={s.img} alt={t(`landing.showcase.${s.key}.title`)} />
                  </Reveal>
                </Box>
              </Box>
            ))}
          </Stack>
        </Container>
      </Box>

      {/* Client app */}
      <Box id="clients" sx={{ py: { xs: 8, md: 12 }, bgcolor: band, borderTop: 1, borderBottom: 1, borderColor: "divider" }}>
        <Container maxWidth="lg">
          <Reveal>
            <SectionHeading center eyebrow={t("landing.clientApp.eyebrow")} title={t("landing.clientApp.title")} subtitle={t("landing.clientApp.desc")} />
          </Reveal>
          <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", sm: "repeat(3, 1fr)" }, gap: { xs: 5, sm: 3, md: 5 }, justifyItems: "center", alignItems: "start" }}>
            {CLIENT_SCREENS.map((c, i) => (
              <Reveal key={c.key} delay={i * 140} y={48}>
                <Stack alignItems="center" spacing={2} sx={{ mt: { sm: i === 1 ? -3 : 3 } }}>
                  <PhoneFrame src={c.img} alt={t(`landing.clientApp.${c.key}.title`)} width={{ xs: 250, sm: 200, md: 260 }} />
                  <Box sx={{ textAlign: "center", maxWidth: 260 }}>
                    <Typography fontWeight={800}>{t(`landing.clientApp.${c.key}.title`)}</Typography>
                    <Typography variant="body2" color="text.secondary" sx={{ lineHeight: 1.6 }}>
                      {t(`landing.clientApp.${c.key}.desc`)}
                    </Typography>
                  </Box>
                </Stack>
              </Reveal>
            ))}
          </Box>
        </Container>
      </Box>

      {/* Coach page + QR */}
      <Box id="page" sx={{ py: { xs: 8, md: 12 } }}>
        <Container maxWidth="lg">
          <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "1fr 1fr" }, gap: { xs: 5, md: 7 }, alignItems: "center" }}>
            <Reveal>
              <SectionHeading eyebrow={t("landing.site.eyebrow")} title={t("landing.site.title")} subtitle={t("landing.site.desc")} />
              <Box
                sx={{
                  mt: 2.5,
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 1,
                  px: 1.75,
                  py: 1,
                  borderRadius: 2,
                  border: 1,
                  borderColor: "divider",
                  fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
                  fontSize: 14,
                  direction: "ltr",
                }}
              >
                <Globe size={15} />
                <span>{typeof window !== "undefined" ? window.location.host : ""}/c/</span>
                <Box component="span" sx={{ color: "primary.main", fontWeight: 700 }}>
                  your-name
                </Box>
              </Box>
              <CheckList items={list("landing.site")} />
            </Reveal>
            <Reveal delay={120} y={40}>
              <Box sx={{ position: "relative", pb: { xs: 4, md: 6 }, paddingInlineEnd: { xs: "32px", md: "64px" } }}>
                <BrowserFrame src="/landing/coach-site-share.webp" alt={t("landing.alt.share")} />
                <Box sx={{ position: "absolute", insetInlineEnd: 0, bottom: 0, animation: "landingFloat 8s ease-in-out infinite" }}>
                  <PhoneFrame src="/landing/coach-page-mobile.webp" alt={t("landing.alt.coachPage")} width={{ xs: 130, md: 180 }} />
                </Box>
              </Box>
            </Reveal>
          </Box>
        </Container>
      </Box>

      {/* How it works */}
      <Box id="how" sx={{ py: { xs: 8, md: 12 }, bgcolor: band, borderTop: 1, borderBottom: 1, borderColor: "divider" }}>
        <Container maxWidth="lg">
          <Reveal>
            <SectionHeading center eyebrow={t("landing.steps.eyebrow")} title={t("landing.steps.title")} />
          </Reveal>
          <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "repeat(3, 1fr)" }, gap: 2.5 }}>
            {STEPS.map((step, i) => (
              <Reveal key={step.key} delay={i * 120}>
                <Box sx={{ p: 3, height: "100%", borderRadius: 3, border: 1, borderColor: "divider", bgcolor: "background.paper" }}>
                  <Stack direction="row" alignItems="center" spacing={1.5} sx={{ mb: 1.5 }}>
                    <Box sx={{ width: 44, height: 44, borderRadius: 2, display: "grid", placeItems: "center", color: "primary.main", bgcolor: (th) => alpha(th.palette.primary.main, 0.12) }}>
                      {step.icon}
                    </Box>
                    <Typography variant="overline" color="text.secondary" fontWeight={800}>
                      {String(i + 1).padStart(2, "0")}
                    </Typography>
                  </Stack>
                  <Typography variant="h6" fontWeight={800} gutterBottom>
                    {t(`landing.steps.${step.key}.title`)}
                  </Typography>
                  <Typography color="text.secondary" sx={{ lineHeight: 1.65 }}>
                    {t(`landing.steps.${step.key}.desc`)}
                  </Typography>
                </Box>
              </Reveal>
            ))}
          </Box>
        </Container>
      </Box>

      {/* Pillars */}
      <Box id="ai" sx={{ py: { xs: 8, md: 12 } }}>
        <Container maxWidth="lg">
          <Reveal>
            <SectionHeading center eyebrow={t("landing.pillarsEyebrow")} title={t("landing.pillarsTitle")} subtitle={t("landing.pillarsSubtitle")} />
          </Reveal>
          <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "repeat(3, 1fr)" }, gap: 2.5 }}>
            {PILLARS.map((pillar, i) => (
              <Reveal key={pillar.id} delay={i * 100}>
                <PillarCard pillar={pillar} t={t} isDark={isDark} />
              </Reveal>
            ))}
          </Box>
        </Container>
      </Box>

      {/* Footer CTA */}
      <Box sx={{ py: { xs: 8, md: 11 }, background: `radial-gradient(ellipse 60% 80% at 50% 100%, ${glow(theme.palette.primary.main, 0.18)} 0%, transparent 70%)` }}>
        <Container maxWidth="sm" sx={{ textAlign: "center" }}>
          <Reveal>
            <Typography variant="h3" component="h2" fontWeight={800} letterSpacing="-0.03em" sx={{ fontSize: { xs: "2rem", md: "2.6rem" }, mb: 1.5 }}>
              {t("landing.footerTitle")}
            </Typography>
            <Typography color="text.secondary" sx={{ mb: 4, lineHeight: 1.7, fontSize: { md: "1.1rem" } }}>
              {t("landing.footerSubtitle")}
            </Typography>
            <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} justifyContent="center">
              <Button component={RouterLink} to="/register" variant="contained" size="large" endIcon={<ArrowRight size={18} style={theme.direction === "rtl" ? { transform: "scaleX(-1)" } : undefined} />} sx={{ px: 3.5, py: 1.4, borderRadius: 2.5, fontWeight: 700 }}>
                {t("landing.ctaStart")}
              </Button>
              <Button component={RouterLink} to="/client/login" variant="outlined" size="large" sx={{ px: 3.5, py: 1.4, borderRadius: 2.5, fontWeight: 700 }}>
                {t("landing.ctaClient")}
              </Button>
            </Stack>
          </Reveal>
        </Container>
      </Box>

      <Box component="footer" sx={{ py: 3, borderTop: 1, borderColor: "divider" }}>
        <Container maxWidth="lg">
          <Stack direction={{ xs: "column", sm: "row" }} justifyContent="space-between" alignItems="center" spacing={1}>
            <Stack direction="row" alignItems="center" spacing={1}>
              <BrandMark size={24} contrast={isDark ? coachBrand.layoutBg : "#fff"} />
              <Typography variant="body2" color="text.secondary">
                © {new Date().getFullYear()} {t("landing.footerCopy")}
              </Typography>
            </Stack>
            <Stack direction="row" spacing={1}>
              <Button component={RouterLink} to="/login" size="small" color="inherit">
                {t("landing.navSignIn")}
              </Button>
              <Button component={RouterLink} to="/register" size="small" color="inherit">
                {t("landing.navStartFree")}
              </Button>
              <Button component={RouterLink} to="/client/login" size="small" color="inherit">
                {t("clientAuth.clientPortal")}
              </Button>
              <Button component={RouterLink} to="/privacy" size="small" color="inherit">
                {t("privacy.title")}
              </Button>
            </Stack>
          </Stack>
        </Container>
      </Box>
    </Box>
  );
}
