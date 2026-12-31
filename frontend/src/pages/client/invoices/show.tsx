import ArrowBackIcon from "@mui/icons-material/ArrowBack";
import PictureAsPdfIcon from "@mui/icons-material/PictureAsPdf";
import LoadingButton from "@mui/lab/LoadingButton";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import Chip from "@mui/material/Chip";
import CircularProgress from "@mui/material/CircularProgress";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink, useParams, useSearchParams } from "react-router-dom";

import {
  apiClientInvoice,
  apiClientPayInvoice,
  apiClientSyncInvoicePayment,
  downloadClientInvoicePdf,
  type ClientPortalInvoice,
  clientInvoiceState,
  CLIENT_INVOICE_STATE_COLOR,
} from "../../../lib/clientPortalApi";
import { PayOnlineComingSoon } from "../../../components/payments/InvoicePayment";
import { useClientMe } from "../../../contexts/ClientMeContext";
import { downloadBlob } from "../../../lib/downloadBlob";
import { formatMoney } from "../../../lib/money";
import { useAppMessage } from "../../../lib/useAppMessage";

export function ClientInvoiceShowPage() {
  const { id } = useParams<{ id: string }>();
  const invoiceId = id ? Number(id) : Number.NaN;
  const { t, i18n } = useTranslation();
  const message = useAppMessage();
  const { me } = useClientMe();
  const [inv, setInv] = useState<ClientPortalInvoice | null>(null);
  const [loading, setLoading] = useState(true);
  const [pdfBusy, setPdfBusy] = useState(false);
  const [paying, setPaying] = useState(false);
  const [searchParams, setSearchParams] = useSearchParams();
  // Set when the client has just come back from the payment page.
  const [returned] = useState(() => searchParams.get("payment") === "return");
  const [syncFailed, setSyncFailed] = useState(false);

  useEffect(() => {
    if (!Number.isFinite(invoiceId)) return;
    let cancelled = false;
    setLoading(true);
    const load = async () => {
      const data = await apiClientInvoice(invoiceId);
      // A payment was started: check how it ended, in case the provider's notice hasn't arrived.
      if (!data.online_payment) return data;
      try {
        return await apiClientSyncInvoicePayment(invoiceId);
      } catch {
        if (!cancelled) setSyncFailed(true);
        return data;
      }
    };
    load()
      .then((data) => {
        if (!cancelled) setInv(data);
      })
      .catch((e: unknown) => {
        if (!cancelled) message.error(e instanceof Error ? e.message : String(e));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [invoiceId, message]);

  useEffect(() => {
    if (searchParams.has("payment")) setSearchParams({}, { replace: true });
  }, [searchParams, setSearchParams]);

  // The browser's Back button can restore this page as it was left, with the button still spinning.
  useEffect(() => {
    const onShow = (e: PageTransitionEvent) => {
      if (e.persisted) window.location.reload();
    };
    window.addEventListener("pageshow", onShow);
    return () => window.removeEventListener("pageshow", onShow);
  }, []);

  const onPay = async () => {
    if (!inv) return;
    setPaying(true);
    try {
      const out = await apiClientPayInvoice(inv.id);
      if (out.checkout_url) {
        window.location.assign(out.checkout_url);
        return;
      }
      setInv(await apiClientInvoice(inv.id));
    } catch {
      message.error(t("payments.startFailed"));
    }
    setPaying(false);
  };

  const onPdf = async () => {
    if (!inv) return;
    setPdfBusy(true);
    try {
      const blob = await downloadClientInvoicePdf(inv.id);
      downloadBlob(blob, `invoice-${inv.reference ?? inv.id}.pdf`);
    } catch (e: unknown) {
      message.error(e instanceof Error ? e.message : String(e));
    } finally {
      setPdfBusy(false);
    }
  };

  if (!Number.isFinite(invoiceId)) {
    return (
      <Typography color="error">
        {t("clientPortal.invalidInvoice")}{" "}
        <Button component={RouterLink} to="/client/invoices">
          {t("clientPortal.backToInvoices")}
        </Button>
      </Typography>
    );
  }

  if (loading) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 6 }}>
        <CircularProgress />
      </Box>
    );
  }

  if (!inv) {
    return (
      <Typography color="error">
        {t("clientPortal.invoiceNotFound")}{" "}
        <Button component={RouterLink} to="/client/invoices">
          {t("clientPortal.backToInvoices")}
        </Button>
      </Typography>
    );
  }

  const instructions = me?.coach_payment_instructions?.trim();

  return (
    <Stack spacing={2}>
      <Button component={RouterLink} to="/client/invoices" startIcon={<ArrowBackIcon />} sx={{ alignSelf: "flex-start" }}>
        {t("clientPortal.backToInvoices")}
      </Button>

      <Stack direction="row" justifyContent="space-between" alignItems="flex-start" gap={1}>
        <Box>
          <Typography variant="h5">{inv.reference ?? `#${inv.id}`}</Typography>
          <Chip
            size="small"
            sx={{ mt: 1 }}
            color={CLIENT_INVOICE_STATE_COLOR[clientInvoiceState(inv)]}
            label={t(`clientPortal.invoiceState.${clientInvoiceState(inv)}`)}
          />
        </Box>
        <LoadingButton variant="outlined" startIcon={<PictureAsPdfIcon />} loading={pdfBusy} onClick={() => void onPdf()}>
          {t("clientPortal.downloadPdf")}
        </LoadingButton>
      </Stack>

      {inv.status === "paid" ? (
        returned ? <Alert severity="success">{t("payments.onlineThanks")}</Alert> : null
      ) : inv.online_payment === "processing" ? (
        <Alert severity="info">{t("payments.onlineProcessing")}</Alert>
      ) : syncFailed ? (
        <Alert severity="warning">{t("payments.onlineUnknown")}</Alert>
      ) : returned ? (
        <Alert severity="info">{t("payments.onlineNotCompleted")}</Alert>
      ) : null}

      <Card variant="outlined">
        <CardContent>
          <Stack spacing={1.5}>
            <Row label={t("clientPortal.amount")} value={formatMoney(inv.amount, inv.currency, i18n.language)} />
            <Row
              label={t("clientPortal.due")}
              value={inv.due_date ? dayjs(inv.due_date).format("MMM D, YYYY") : t("clientPortal.noDueDate")}
            />
            {inv.status === "paid" && inv.paid_at ? (
              <Row label={t("clientPortal.paidAt")} value={dayjs(inv.paid_at).format("MMM D, YYYY")} />
            ) : null}
            {inv.status === "paid" && inv.payment_method ? (
              <Row label={t("payments.method")} value={t(`payments.methods.${inv.payment_method}`)} />
            ) : null}
            {inv.invoice_period_start || inv.invoice_period_end ? (
              <Row
                label={t("clientPortal.period")}
                value={`${inv.invoice_period_start ? dayjs(inv.invoice_period_start).format("MMM D, YYYY") : "—"} – ${inv.invoice_period_end ? dayjs(inv.invoice_period_end).format("MMM D, YYYY") : "—"}`}
              />
            ) : null}
            {inv.notes ? (
              <Box>
                <Typography variant="caption" color="text.secondary">
                  {t("clientPortal.notes")}
                </Typography>
                <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>
                  {inv.notes}
                </Typography>
              </Box>
            ) : null}
          </Stack>
        </CardContent>
      </Card>

      {inv.status !== "paid" && inv.status !== "cancelled" ? (
        <Card variant="outlined">
          <CardContent>
            <Stack spacing={1.5}>
              <Typography variant="subtitle1" fontWeight={700}>
                {t("clientPortal.payCoachDirectly")}
              </Typography>
              {inv.can_pay_online && inv.online_payment !== "processing" ? (
                <Box>
                  <LoadingButton variant="contained" loading={paying} onClick={() => void onPay()}>
                    {t("payments.payAmountOnline", { amount: formatMoney(inv.amount, inv.currency, i18n.language) })}
                  </LoadingButton>
                </Box>
              ) : null}
              {instructions || !inv.can_pay_online ? (
                <Typography variant="body2" color="text.secondary" sx={{ whiteSpace: "pre-wrap" }}>
                  {instructions || t("clientPortal.payCoachDirectlyDefault", { coach: me?.coach_name ?? "" })}
                </Typography>
              ) : null}
              {inv.can_pay_online ? null : (
                <Box>
                  <PayOnlineComingSoon />
                </Box>
              )}
            </Stack>
          </CardContent>
        </Card>
      ) : null}
    </Stack>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <Stack direction="row" justifyContent="space-between" gap={2}>
      <Typography variant="body2" color="text.secondary">
        {label}
      </Typography>
      <Typography variant="body2" fontWeight={600}>
        {value}
      </Typography>
    </Stack>
  );
}
