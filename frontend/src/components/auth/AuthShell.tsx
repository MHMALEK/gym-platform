import Box from "@mui/material/Box";
import CircularProgress from "@mui/material/CircularProgress";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { alpha, useTheme } from "@mui/material/styles";
import { Check } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink } from "react-router-dom";

import { coachBrand } from "../../theme/brand";
import { useThemeMode } from "../../theme/ThemeModeContext";
import { BrandMark } from "../BrandMark";
import { LanguageSwitcher } from "../LanguageSwitcher";
import { BrowserFrame, PhoneFrame } from "../marketing/DeviceFrames";
import { ThemeSwitcher } from "../ThemeSwitcher";

type Props = {
  audience: "coach" | "client";
  title: string;
  subtitle?: string;
  /** Shown instead of the form while an existing session is being resumed. */
  busyText?: string | null;
  children: ReactNode;
  footer?: ReactNode;
};

/**
 * Split-screen layout shared by the coach and client sign-in / sign-up pages:
 * the form on one side, a product preview for the audience on the other.
 */
export function AuthShell({ audience, title, subtitle, busyText, children, footer }: Props) {
  const { t } = useTranslation();
  const theme = useTheme();
  const { mode } = useThemeMode();
  const isDark = mode === "dark";

  const points = [1, 2, 3].map((n) => t(`authShell.${audience}.b${n}`));

  return (
    <Box
      sx={{
        minHeight: "100vh",
        display: "grid",
        gridTemplateColumns: { xs: "1fr", md: "minmax(0, 1fr) minmax(0, 1.05fr)" },
        bgcolor: "background.default",
        color: "text.primary",
        "@keyframes authRise": { from: { opacity: 0, transform: "translateY(14px)" }, to: { opacity: 1, transform: "none" } },
        "@media (prefers-reduced-motion: reduce)": { "& *": { animation: "none !important" } },
      }}
    >
      <Stack sx={{ minHeight: "100vh", px: { xs: 2.5, sm: 5 }, py: 2.5 }}>
        <Stack direction="row" alignItems="center" justifyContent="space-between">
          <Stack direction="row" alignItems="center" spacing={1.25} component={RouterLink} to="/" sx={{ textDecoration: "none", color: "inherit" }}>
            <BrandMark size={30} contrast={isDark ? coachBrand.layoutBg : "#fff"} />
            <Typography fontWeight={800} letterSpacing="-0.02em">
              {t("app.title")}
            </Typography>
          </Stack>
          <Stack direction="row" alignItems="center" spacing={0.5}>
            <ThemeSwitcher />
            <LanguageSwitcher />
          </Stack>
        </Stack>

        <Box sx={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", py: { xs: 5, md: 6 } }}>
          <Box sx={{ width: "100%", maxWidth: 400, animation: "authRise 0.6s cubic-bezier(0.2,0.7,0.2,1) both" }}>
            <Typography variant="overline" color="primary.main" fontWeight={800} letterSpacing="0.12em">
              {t(`authShell.${audience}.eyebrow`)}
            </Typography>
            <Typography component="h1" variant="h4" fontWeight={800} letterSpacing="-0.03em" sx={{ mt: 0.5, mb: subtitle ? 1 : 3 }}>
              {title}
            </Typography>
            {subtitle ? (
              <Typography color="text.secondary" sx={{ mb: 3, lineHeight: 1.65 }}>
                {subtitle}
              </Typography>
            ) : null}
            {busyText ? (
              <Stack direction="row" spacing={1.5} alignItems="center" sx={{ py: 3 }} role="status">
                <CircularProgress size={22} />
                <Typography color="text.secondary">{busyText}</Typography>
              </Stack>
            ) : (
              children
            )}
            {footer ? <Box sx={{ mt: 3 }}>{footer}</Box> : null}
          </Box>
        </Box>

        <Typography variant="caption" color="text.secondary" sx={{ textAlign: "center" }}>
          <Link component={RouterLink} to="/" color="inherit">
            {t("landing.backHome")}
          </Link>
          {" · "}
          <Link component={RouterLink} to="/privacy" color="inherit">
            {t("privacy.title")}
          </Link>
        </Typography>
      </Stack>

      <Box
        aria-hidden
        sx={{
          display: { xs: "none", md: "flex" },
          position: "sticky",
          top: 0,
          height: "100vh",
          overflow: "hidden",
          flexDirection: "column",
          justifyContent: "center",
          px: 6,
          borderInlineStart: 1,
          borderColor: "divider",
          background: `
            radial-gradient(ellipse 80% 60% at 80% 0%, ${alpha(theme.palette.primary.main, isDark ? 0.22 : 0.16)} 0%, transparent 60%),
            radial-gradient(ellipse 70% 50% at 0% 100%, ${alpha("#818cf8", isDark ? 0.18 : 0.12)} 0%, transparent 60%),
            ${isDark ? "#08080a" : "#f4f5f8"}
          `,
        }}
      >
        <Box sx={{ maxWidth: 520 }}>
          <Typography variant="h4" fontWeight={800} letterSpacing="-0.03em" sx={{ mb: 2, lineHeight: 1.2 }}>
            {t(`authShell.${audience}.headline`)}
          </Typography>
          <Stack spacing={1.25} sx={{ mb: 5 }}>
            {points.map((p) => (
              <Stack key={p} direction="row" spacing={1.25} alignItems="center">
                <Check size={18} color={theme.palette.primary.main} strokeWidth={3} />
                <Typography color="text.secondary">{p}</Typography>
              </Stack>
            ))}
          </Stack>
        </Box>
        {audience === "coach" ? (
          <Box sx={{ width: "135%", maxWidth: 900, animation: "authRise 0.9s 0.15s cubic-bezier(0.2,0.7,0.2,1) both" }}>
            <BrowserFrame src="/landing/coach-desk.webp" alt="" />
          </Box>
        ) : (
          <Stack direction="row" spacing={3} sx={{ animation: "authRise 0.9s 0.15s cubic-bezier(0.2,0.7,0.2,1) both" }}>
            <PhoneFrame src="/landing/client-home.webp" alt="" width={230} />
            <Box sx={{ mt: 6 }}>
              <PhoneFrame src="/landing/client-workout.webp" alt="" width={230} />
            </Box>
          </Stack>
        )}
      </Box>
    </Box>
  );
}
