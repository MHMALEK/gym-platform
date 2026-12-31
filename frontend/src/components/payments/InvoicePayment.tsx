import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { DatePicker } from "@mui/x-date-pickers/DatePicker";
import dayjs, { type Dayjs } from "dayjs";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { apiPrefix, authBearerHeaders, authHeaders } from "../../lib/api";
import { fetchCanPayOnline, ONLINE_PAYMENT_PROVIDERS, PAYMENT_METHODS, paymentSummary, type PaymentInvoice } from "../../lib/payments";
import { useAppMessage } from "../../lib/useAppMessage";


async function post(path: string, body?: unknown): Promise<string | null> {
  const res = await fetch(`${apiPrefix}${path}`, {
    method: "POST",
    headers: authHeaders(),
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.ok) return null;
  const text = await res.text();
  try {
    const detail = (JSON.parse(text) as { detail?: unknown }).detail;
    return typeof detail === "string" ? detail : text;
  } catch {
    return text;
  }
}

/** Date, method, reference and note for a payment received outside the app. */
export function RecordPaymentDialog({
  invoice,
  open,
  onClose,
  onRecorded,
}: {
  invoice: PaymentInvoice | null;
  open: boolean;
  onClose: () => void;
  onRecorded: () => void;
}) {
  const { t } = useTranslation();
  const message = useAppMessage();
  const [paidOn, setPaidOn] = useState<Dayjs | null>(dayjs());
  const [method, setMethod] = useState<string>("cash");
  const [reference, setReference] = useState("");
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);

  const save = async () => {
    if (!invoice) return;
    setSaving(true);
    const err = await post(`/invoices/${invoice.id}/record-payment`, {
      paid_on: paidOn ? paidOn.format("YYYY-MM-DD") : null,
      method,
      reference: reference || null,
      note: note || null,
    });
    setSaving(false);
    if (err) {
      message.error(err);
      return;
    }
    message.success(t("payments.recorded"));
    setReference("");
    setNote("");
    onRecorded();
    onClose();
  };

  return (
    <Dialog open={open} onClose={onClose} maxWidth="xs" fullWidth>
      <DialogTitle>{t("payments.recordTitle")}</DialogTitle>
      <DialogContent>
        {invoice?.amount != null ? (
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            {t("payments.amountLine", { amount: `${invoice.amount} ${invoice.currency ?? ""}`.trim() })}
          </Typography>
        ) : null}
        <Stack spacing={2} sx={{ mt: 1 }}>
          <DatePicker
            label={t("payments.paidOn")}
            value={paidOn}
            onChange={setPaidOn}
            disableFuture
            slotProps={{ textField: { fullWidth: true } }}
          />
          <TextField select label={t("payments.method")} value={method} onChange={(e) => setMethod(e.target.value)} fullWidth>
            {PAYMENT_METHODS.map((m) => (
              <MenuItem key={m} value={m}>
                {t(`payments.methods.${m}`)}
              </MenuItem>
            ))}
          </TextField>
          <TextField
            label={t("payments.reference")}
            value={reference}
            onChange={(e) => setReference(e.target.value)}
            inputProps={{ maxLength: 128 }}
            fullWidth
          />
          <TextField
            label={t("payments.note")}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            multiline
            minRows={2}
            inputProps={{ maxLength: 2000 }}
            fullWidth
          />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>{t("actions.cancel")}</Button>
        <Button variant="contained" onClick={() => void save()} disabled={saving || !paidOn}>
          {t("payments.markPaid")}
        </Button>
      </DialogActions>
    </Dialog>
  );
}

/** "Pay online" stays visible but disabled where no payment provider is connected. */
export function PayOnlineComingSoon({ size = "medium" }: { size?: "small" | "medium" }) {
  const { t } = useTranslation();
  return (
    <Tooltip title={t("payments.payOnlineTooltip")}>
      <span>
        <Button variant="outlined" size={size} disabled>
          {t("payments.payOnlineSoon")}
        </Button>
      </span>
    </Tooltip>
  );
}


/** Status, record/revert actions and whether the client can pay online, for one invoice. */
export function InvoicePaymentPanel({ invoice, onChanged }: { invoice: PaymentInvoice; onChanged: () => void }) {
  const { t } = useTranslation();
  const message = useAppMessage();
  const [open, setOpen] = useState(false);
  const paid = invoice.status === "paid";
  const cancelled = invoice.status === "cancelled";
  const paidOnline = paid && ONLINE_PAYMENT_PROVIDERS.includes(invoice.payment_provider ?? "");
  const currency = invoice.currency ?? "USD";
  const [online, setOnline] = useState<boolean | null>(null);

  useEffect(() => {
    let ignore = false;
    void fetchCanPayOnline(apiPrefix, authBearerHeaders(), currency).then((v) => {
      if (!ignore) setOnline(v);
    });
    return () => {
      ignore = true;
    };
  }, [currency]);

  const revert = async () => {
    if (!window.confirm(t(paidOnline ? "payments.revertOnlineConfirm" : "payments.revertConfirm"))) return;
    const err = await post(`/invoices/${invoice.id}/revert-payment`);
    if (err) {
      message.error(err);
      return;
    }
    message.success(t("payments.reverted"));
    onChanged();
  };

  return (
    <Stack spacing={1} sx={{ mb: 2 }}>
      <Stack direction="row" gap={1} alignItems="center" flexWrap="wrap">
        <Chip
          size="small"
          color={paid ? "success" : cancelled ? "default" : "warning"}
          label={paid ? paymentSummary(t, invoice) : t(`invoices.status.${invoice.status ?? "pending"}`)}
        />
        {paid ? (
          <Button size="small" onClick={() => void revert()}>
            {t("payments.markUnpaid")}
          </Button>
        ) : cancelled ? null : (
          <Button size="small" variant="contained" onClick={() => setOpen(true)}>
            {t("payments.record")}
          </Button>
        )}
        {paid || cancelled ? null : online ? (
          <Typography variant="body2" color="text.secondary">
            {t("payments.clientCanPayOnline")}
          </Typography>
        ) : online === false ? (
          <PayOnlineComingSoon size="small" />
        ) : null}
      </Stack>
      {paid && (invoice.payment_reference || invoice.payment_note) ? (
        <Typography variant="body2" color="text.secondary">
          {[invoice.payment_reference, invoice.payment_note].filter(Boolean).join(" — ")}
        </Typography>
      ) : null}
      <RecordPaymentDialog invoice={invoice} open={open} onClose={() => setOpen(false)} onRecorded={onChanged} />
    </Stack>
  );
}
