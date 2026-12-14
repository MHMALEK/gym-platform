import dayjs from "dayjs";

export const PAYMENT_METHODS = ["cash", "bank_transfer", "card_in_person", "other"] as const;

export type PaymentInvoice = {
  id: number | string;
  status?: string | null;
  amount?: number | string | null;
  currency?: string | null;
  paid_at?: string | null;
  payment_method?: string | null;
  payment_reference?: string | null;
  payment_note?: string | null;
};

export function paymentSummary(t: (k: string, o?: Record<string, unknown>) => string, inv: PaymentInvoice): string | null {
  if (inv.status !== "paid") return null;
  const date = inv.paid_at ? dayjs(inv.paid_at).format("MMM D, YYYY") : null;
  const method = inv.payment_method ? t(`payments.methods.${inv.payment_method}`) : null;
  return [date ? t("payments.paidOnDate", { date }) : t("payments.paid"), method].filter(Boolean).join(" · ");
}

let cachedCurrency: Promise<string> | null = null;

/** The coach's default currency from /me, fetched once per page load. */
export function fetchCoachDefaultCurrency(apiPrefix: string, headers: HeadersInit): Promise<string> {
  cachedCurrency ??= fetch(`${apiPrefix}/me`, { headers })
    .then((r) => (r.ok ? r.json() : null))
    .then((me: { default_currency?: string } | null) => me?.default_currency || "USD")
    .catch(() => "USD");
  return cachedCurrency;
}

export function resetCoachDefaultCurrencyCache(): void {
  cachedCurrency = null;
}
