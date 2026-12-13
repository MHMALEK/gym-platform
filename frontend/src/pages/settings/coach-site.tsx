import AddIcon from "@mui/icons-material/Add";
import CloseIcon from "@mui/icons-material/Close";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import PaletteOutlinedIcon from "@mui/icons-material/PaletteOutlined";
import VisibilityOutlinedIcon from "@mui/icons-material/VisibilityOutlined";
import LoadingButton from "@mui/lab/LoadingButton";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import CircularProgress from "@mui/material/CircularProgress";
import Dialog from "@mui/material/Dialog";
import IconButton from "@mui/material/IconButton";
import Toolbar from "@mui/material/Toolbar";
import FormControlLabel from "@mui/material/FormControlLabel";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink } from "react-router-dom";

import { CoachSiteView } from "../../components/coachSite/CoachSiteView";
import { SharePanel } from "../../components/coachSite/SharePanel";
import { PageHeader } from "../../components/layout/PageHeader";
import {
  fetchMyCoachSite,
  patchMyCoachSite,
  type CoachPublicSiteRead,
  type CoachSiteCoachRead,
  type CoachSiteContent,
} from "../../lib/coachSiteApi";

const MAX_SERVICES = 6;
import { useAppMessage } from "../../lib/useAppMessage";

export function CoachSiteSettingsPage() {
  const { t } = useTranslation();
  const message = useAppMessage();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [slug, setSlug] = useState("");
  const [published, setPublished] = useState(false);
  const [content, setContent] = useState<CoachSiteContent | null>(null);
  const [saved, setSaved] = useState<CoachSiteCoachRead | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);

  const apply = (data: CoachSiteCoachRead) => {
    setSaved(data);
    setSlug(data.public_slug ?? "");
    setPublished(data.site_published);
    setContent(data.content);
  };

  const draftSite = useMemo<CoachPublicSiteRead | null>(
    () =>
      saved && content
        ? {
            slug: slug || saved.public_slug || "",
            name: saved.name,
            tagline: saved.tagline,
            primary_color: saved.primary_color,
            logo_url: saved.logo_url,
            invite_code: saved.invite_code,
            content,
          }
        : null,
    [saved, content, slug],
  );

  useEffect(() => {
    let cancelled = false;
    void fetchMyCoachSite()
      .then((data) => {
        if (cancelled) return;
        apply(data);
      })
      .catch((e: unknown) => {
        message.error(e instanceof Error ? e.message : String(e));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [message]);

  const updateContent = (patch: Partial<CoachSiteContent>) => {
    setContent((prev) => (prev ? { ...prev, ...patch } : prev));
  };

  const save = async (): Promise<boolean> => {
    if (!content) return false;
    setSaving(true);
    try {
      const data = await patchMyCoachSite({
        public_slug: slug.trim() || null,
        site_published: published,
        content,
      });
      apply(data);
      message.success(t("coachSite.saved"));
      return true;
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : String(e));
      return false;
    } finally {
      setSaving(false);
    }
  };

  if (loading || !content || !saved || !draftSite) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 8 }}>
        <CircularProgress />
      </Box>
    );
  }

  return (
    <Box sx={{ maxWidth: 880, mx: "auto", width: "100%" }}>
      <PageHeader title={t("coachSite.title")} subtitle={t("coachSite.subtitle")} />

      <Alert
        severity="info"
        sx={{ mb: 2, borderRadius: 2 }}
        action={
          <Button component={RouterLink} to="/settings/branding" size="small" startIcon={<PaletteOutlinedIcon />} sx={{ textTransform: "none" }}>
            {t("coachSite.editBranding")}
          </Button>
        }
      >
        {t("coachSite.hint")}
      </Alert>

      <Card sx={{ mb: 2 }}>
        <CardContent>
          <Typography variant="subtitle2" fontWeight={700} sx={{ mb: 2 }}>
            {t("coachSite.share.title")}
          </Typography>
          <SharePanel
            slug={saved.public_slug}
            published={saved.site_published}
            name={saved.name}
            tagline={saved.tagline}
            primaryColor={saved.primary_color}
            logoUrl={saved.logo_url}
            inviteCode={saved.invite_code}
          />
        </CardContent>
      </Card>

      <Card sx={{ mb: 2 }}>
        <CardContent>
          <Stack spacing={2}>
            <Typography variant="subtitle2" fontWeight={700}>
              {t("coachSite.publishSection")}
            </Typography>
            <TextField
              label={t("coachSite.slugLabel")}
              value={slug}
              onChange={(e) => setSlug(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, ""))}
              helperText={t("coachSite.slugHelp")}
              size="small"
              fullWidth
            />
            <FormControlLabel
              control={<Switch checked={published} onChange={(e) => setPublished(e.target.checked)} />}
              label={t("coachSite.publishedLabel")}
            />
            <Button
              variant="outlined"
              startIcon={<VisibilityOutlinedIcon />}
              onClick={() => setPreviewOpen(true)}
              sx={{ alignSelf: "flex-start", textTransform: "none" }}
            >
              {t("coachSite.preview")}
            </Button>
          </Stack>
        </CardContent>
      </Card>

      <Card sx={{ mb: 2 }}>
        <CardContent>
          <Typography variant="subtitle2" fontWeight={700} sx={{ mb: 2 }}>
            {t("coachSite.heroSection")}
          </Typography>
          <Stack spacing={2}>
            <TextField
              label={t("coachSite.heroHeadline")}
              value={content.hero.headline}
              onChange={(e) => updateContent({ hero: { ...content.hero, headline: e.target.value } })}
              fullWidth
              size="small"
            />
            <TextField
              label={t("coachSite.heroSubheadline")}
              value={content.hero.subheadline}
              onChange={(e) => updateContent({ hero: { ...content.hero, subheadline: e.target.value } })}
              fullWidth
              multiline
              minRows={2}
              size="small"
            />
            <TextField
              label={t("coachSite.heroCta")}
              value={content.hero.cta_label}
              onChange={(e) => updateContent({ hero: { ...content.hero, cta_label: e.target.value } })}
              fullWidth
              size="small"
            />
            <TextField
              label={t("coachSite.heroImage")}
              value={content.hero.hero_image_url ?? ""}
              onChange={(e) =>
                updateContent({ hero: { ...content.hero, hero_image_url: e.target.value.trim() || null } })
              }
              fullWidth
              size="small"
              placeholder="https://… or /uploads/…"
            />
          </Stack>
        </CardContent>
      </Card>

      <Card sx={{ mb: 2 }}>
        <CardContent>
          <Typography variant="subtitle2" fontWeight={700} sx={{ mb: 2 }}>
            {t("coachSite.aboutSection")}
          </Typography>
          <Stack spacing={2}>
            <TextField
              label={t("coachSite.aboutTitle")}
              value={content.about.title}
              onChange={(e) => updateContent({ about: { ...content.about, title: e.target.value } })}
              fullWidth
              size="small"
            />
            <TextField
              label={t("coachSite.aboutBody")}
              value={content.about.body}
              onChange={(e) => updateContent({ about: { ...content.about, body: e.target.value } })}
              fullWidth
              multiline
              minRows={4}
              size="small"
            />
            <TextField
              label={t("coachSite.aboutImage")}
              value={content.about.image_url ?? ""}
              onChange={(e) =>
                updateContent({ about: { ...content.about, image_url: e.target.value.trim() || null } })
              }
              fullWidth
              size="small"
            />
          </Stack>
        </CardContent>
      </Card>

      <Card sx={{ mb: 2 }}>
        <CardContent>
          <Typography variant="subtitle2" fontWeight={700} sx={{ mb: 2 }}>
            {t("coachSite.servicesSection")}
          </Typography>
          <Stack spacing={2}>
            {content.services.map((s, i) => (
              <Stack key={i} spacing={1} sx={{ p: 1.5, borderRadius: 2, bgcolor: "action.hover" }}>
                <Stack direction="row" alignItems="center" justifyContent="space-between">
                  <Typography variant="caption" color="text.secondary" fontWeight={700}>
                    {String(i + 1).padStart(2, "0")}
                  </Typography>
                  <IconButton
                    size="small"
                    aria-label={t("coachSite.removeService")}
                    onClick={() => updateContent({ services: content.services.filter((_, j) => j !== i) })}
                  >
                    <DeleteOutlineIcon fontSize="small" />
                  </IconButton>
                </Stack>
                <TextField
                  label={t("coachSite.serviceTitle")}
                  value={s.title}
                  onChange={(e) => {
                    const services = [...content.services];
                    services[i] = { ...services[i], title: e.target.value };
                    updateContent({ services });
                  }}
                  size="small"
                  fullWidth
                />
                <TextField
                  label={t("coachSite.serviceDesc")}
                  value={s.description}
                  onChange={(e) => {
                    const services = [...content.services];
                    services[i] = { ...services[i], description: e.target.value };
                    updateContent({ services });
                  }}
                  size="small"
                  fullWidth
                  multiline
                  minRows={2}
                />
              </Stack>
            ))}
            {content.services.length < MAX_SERVICES ? (
              <Button
                startIcon={<AddIcon />}
                onClick={() => updateContent({ services: [...content.services, { title: "", description: "" }] })}
                sx={{ alignSelf: "flex-start", textTransform: "none" }}
              >
                {t("coachSite.addService")}
              </Button>
            ) : null}
          </Stack>
        </CardContent>
      </Card>

      <Card sx={{ mb: 3 }}>
        <CardContent>
          <Typography variant="subtitle2" fontWeight={700} sx={{ mb: 2 }}>
            {t("coachSite.contactSection")}
          </Typography>
          <Stack spacing={2}>
            <TextField
              label={t("coachSite.contactEmail")}
              value={content.contact.email}
              onChange={(e) => updateContent({ contact: { ...content.contact, email: e.target.value } })}
              size="small"
              fullWidth
            />
            <TextField
              label={t("coachSite.contactPhone")}
              value={content.contact.phone}
              onChange={(e) => updateContent({ contact: { ...content.contact, phone: e.target.value } })}
              size="small"
              fullWidth
            />
            <TextField
              label={t("coachSite.contactInstagram")}
              value={content.contact.instagram}
              onChange={(e) => updateContent({ contact: { ...content.contact, instagram: e.target.value } })}
              size="small"
              fullWidth
            />
            <TextField
              label={t("coachSite.contactWhatsapp")}
              value={content.contact.whatsapp}
              onChange={(e) => updateContent({ contact: { ...content.contact, whatsapp: e.target.value } })}
              size="small"
              fullWidth
            />
          </Stack>
        </CardContent>
      </Card>

      <Stack direction="row" spacing={1.5} sx={{ position: "sticky", bottom: 16, zIndex: 2 }}>
        <LoadingButton variant="contained" loading={saving} onClick={() => void save()} sx={{ textTransform: "none" }}>
          {t("coachSite.save")}
        </LoadingButton>
        <Button variant="outlined" startIcon={<VisibilityOutlinedIcon />} onClick={() => setPreviewOpen(true)} sx={{ textTransform: "none", bgcolor: "background.paper" }}>
          {t("coachSite.preview")}
        </Button>
      </Stack>

      <Dialog fullScreen open={previewOpen} onClose={() => setPreviewOpen(false)}>
        <Toolbar sx={{ gap: 1, borderBottom: "1px solid", borderColor: "divider" }}>
          <Typography fontWeight={700} sx={{ flex: 1 }}>
            {t("coachSite.previewTitle")}
          </Typography>
          <LoadingButton
            variant="contained"
            loading={saving}
            onClick={() => void save().then((ok) => ok && setPreviewOpen(false))}
            sx={{ textTransform: "none" }}
          >
            {t("coachSite.save")}
          </LoadingButton>
          <IconButton aria-label={t("coachSite.closePreview")} onClick={() => setPreviewOpen(false)}>
            <CloseIcon />
          </IconButton>
        </Toolbar>
        <Box sx={{ overflow: "auto" }}>
          <CoachSiteView site={draftSite} preview />
        </Box>
      </Dialog>
    </Box>
  );
}
