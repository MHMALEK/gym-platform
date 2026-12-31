import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import InputAdornment from "@mui/material/InputAdornment";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { useClientMe } from "../../contexts/ClientMeContext";
import { parseDecimal } from "../../lib/decimalInput";
import { apiUpdateClientMe } from "../../lib/progressApi";
import { useAppMessage } from "../../lib/useAppMessage";

export function ClientProfilePage() {
  const { t } = useTranslation();
  const message = useAppMessage();
  const { me, refresh } = useClientMe();
  const [name, setName] = useState(me?.name ?? "");
  const [phone, setPhone] = useState(me?.phone ?? "");
  const [height, setHeight] = useState(me?.height_cm?.toString() ?? "");
  const [goal, setGoal] = useState(me?.goal ?? "");
  const [errors, setErrors] = useState<{ name?: string; height?: string }>({});
  const [saving, setSaving] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const heightCm = parseDecimal(height);
    const next: typeof errors = {};
    if (!name.trim()) next.name = t("clientProfile.nameRequired");
    if (heightCm != null && !(heightCm >= 50 && heightCm <= 260)) {
      next.height = t("progress.range", { min: 50, max: 260 });
    }
    setErrors(next);
    if (next.name || next.height) return;

    setSaving(true);
    try {
      await apiUpdateClientMe({
        name: name.trim(),
        phone: phone.trim() || null,
        height_cm: heightCm,
        goal: goal.trim() || null,
      });
      await refresh();
      message.success(t("clientProfile.saved"));
    } catch {
      message.error(t("clientProfile.saveFailed"));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Stack spacing={2}>
      <Typography variant="h5">{t("clientProfile.title")}</Typography>
      <Card variant="outlined">
        <CardContent>
          <Stack component="form" spacing={2.5} onSubmit={submit} noValidate>
            <Typography variant="body2" color="text.secondary">
              {t("clientProfile.hint")}
            </Typography>
            <TextField
              required
              label={t("clientProfile.name")}
              value={name}
              onChange={(e) => setName(e.target.value)}
              error={Boolean(errors.name)}
              helperText={errors.name}
              slotProps={{ htmlInput: { maxLength: 255, autoComplete: "name" } }}
            />
            <TextField
              disabled
              label={t("clientProfile.email")}
              value={me?.email ?? ""}
              helperText={t("clientProfile.emailHelp")}
            />
            <TextField
              label={t("clientProfile.phone")}
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              slotProps={{ htmlInput: { maxLength: 64, inputMode: "tel", autoComplete: "tel" } }}
            />
            <TextField
              label={t("clientProfile.height")}
              value={height}
              onChange={(e) => setHeight(e.target.value)}
              error={Boolean(errors.height)}
              helperText={errors.height}
              slotProps={{
                htmlInput: { inputMode: "decimal" },
                input: { endAdornment: <InputAdornment position="end">{t("progress.units.waist_cm")}</InputAdornment> },
              }}
            />
            <TextField
              multiline
              minRows={2}
              label={t("clientProfile.goal")}
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              slotProps={{ htmlInput: { maxLength: 500 } }}
            />
            <Button type="submit" variant="contained" disabled={saving} sx={{ alignSelf: "flex-start" }}>
              {t("clientProfile.save")}
            </Button>
          </Stack>
        </CardContent>
      </Card>
    </Stack>
  );
}
