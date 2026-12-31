import Box from "@mui/material/Box";
import Container from "@mui/material/Container";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink } from "react-router-dom";

import { LanguageSwitcher } from "../../components/LanguageSwitcher";

type Section = { title: string; items: string[] };

const contactEmail = import.meta.env.VITE_CONTACT_EMAIL;

/** Public privacy policy. Google requires one before anyone outside the test list can use Google sign-in. */
export function PrivacyPage() {
  const { t } = useTranslation();
  const sections = t("privacy.sections", { returnObjects: true }) as Section[];

  useEffect(() => {
    document.title = `${t("privacy.title")} · ${t("app.title")}`;
  }, [t]);

  return (
    <Box sx={{ minHeight: "100vh", bgcolor: "background.default", color: "text.primary" }}>
      <Container maxWidth="sm" sx={{ py: { xs: 3, md: 6 } }}>
        <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 5 }}>
          <Link component={RouterLink} to="/" color="inherit" fontWeight={800} underline="none">
            {t("app.title")}
          </Link>
          <LanguageSwitcher />
        </Stack>
        <Typography component="h1" variant="h4" fontWeight={800}>
          {t("privacy.title")}
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mt: 1, mb: 3 }}>
          {t("privacy.updated")}
        </Typography>
        <Typography sx={{ lineHeight: 1.8 }}>{t("privacy.intro")}</Typography>
        {sections.map((section) => (
          <Box key={section.title} component="section" sx={{ mt: 4 }}>
            <Typography component="h2" variant="h6" fontWeight={700}>
              {section.title}
            </Typography>
            <Box component="ul" sx={{ mt: 1, mb: 0, paddingInlineStart: 2.5 }}>
              {section.items.map((item) => (
                <Typography key={item} component="li" sx={{ lineHeight: 1.8, mb: 1 }}>
                  {item}
                </Typography>
              ))}
            </Box>
          </Box>
        ))}
        <Typography sx={{ mt: 4, lineHeight: 1.8 }}>
          {contactEmail ? t("privacy.contact", { email: contactEmail }) : t("privacy.contactFallback")}
        </Typography>
      </Container>
    </Box>
  );
}
