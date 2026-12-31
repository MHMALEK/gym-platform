import SaveIcon from "@mui/icons-material/Save";
import LoadingButton from "@mui/lab/LoadingButton";
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { apiErrorDetail, apiPrefix, authBearerHeaders } from "../../lib/api";
import { patchCoachProfile } from "../../lib/coachProfileApi";
import { resetCoachDefaultCurrencyCache } from "../../lib/payments";
import { useAppMessage } from "../../lib/useAppMessage";

/** Default currency and the "how to pay me" text clients see on unpaid invoices. */
export function PaymentSettingsCard() {
  const { t } = useTranslation();
  const message = useAppMessage();
  const [currency, setCurrency] = useState("");
  const [instructions, setInstructions] = useState("");
  const [online, setOnline] = useState<string[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void fetch(`${apiPrefix}/me`, { headers: authBearerHeaders() })
      .then((r) => (r.ok ? r.json() : null))
      .then((me: { default_currency?: string; payment_instructions?: string | null; online_payment_currencies?: string[] } | null) => {
        if (cancelled || !me) return;
        setCurrency(me.default_currency ?? "USD");
        setInstructions(me.payment_instructions ?? "");
        setOnline(me.online_payment_currencies ?? []);
        setLoaded(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const valid = /^[A-Za-z]{3}$/.test(currency.trim());

  const save = async () => {
    setSaving(true);
    try {
      await patchCoachProfile({ default_currency: currency.trim().toUpperCase(), payment_instructions: instructions });
      setCurrency(currency.trim().toUpperCase());
      resetCoachDefaultCurrencyCache();
      message.success(t("payments.settingsSaved"));
    } catch (e) {
      message.error(apiErrorDetail(e) ?? String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card variant="outlined" sx={{ mt: 3 }}>
      <CardContent>
        <Typography variant="h6">{t("payments.settingsTitle")}</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          {online.length === 0
            ? t("payments.settingsIntro")
            : t("payments.settingsIntroOnline", {
                providers: [
                  online.includes("*") ? t("payments.providers.stripe") : null,
                  online.includes("IRR") ? t("payments.providers.zarinpal") : null,
                ]
                  .filter(Boolean)
                  .join(t("payments.providers.separator")),
              })}
        </Typography>
        <Stack spacing={2} sx={{ maxWidth: 560 }}>
          <TextField
            label={t("payments.defaultCurrency")}
            value={currency}
            onChange={(e) => setCurrency(e.target.value)}
            helperText={valid || !loaded ? t("payments.defaultCurrencyHint") : t("payments.currencyInvalid")}
            error={loaded && !valid}
            inputProps={{ maxLength: 3, style: { textTransform: "uppercase" } }}
            sx={{ maxWidth: 200 }}
            disabled={!loaded}
          />
          <TextField
            label={t("payments.instructions")}
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
            placeholder={t("payments.instructionsPlaceholder")}
            helperText={t("payments.instructionsHint")}
            multiline
            minRows={3}
            inputProps={{ maxLength: 4000 }}
            disabled={!loaded}
          />
          <LoadingButton
            variant="contained"
            startIcon={<SaveIcon />}
            loading={saving}
            disabled={!loaded || !valid}
            onClick={() => void save()}
            sx={{ alignSelf: "flex-start" }}
          >
            {t("actions.save")}
          </LoadingButton>
        </Stack>
      </CardContent>
    </Card>
  );
}
