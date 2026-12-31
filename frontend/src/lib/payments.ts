import type { TFunction } from "i18next";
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
  payment_provider?: string | null;
};

export function paymentSummary(t: TFunction, inv: PaymentInvoice): string | null {
  if (inv.status !== "paid") return null;
  const date = inv.paid_at ? dayjs(inv.paid_at).format("MMM D, YYYY") : null;
  const method = inv.payment_method ? t(`payments.methods.${inv.payment_method}`) : null;
  return [date ? t("payments.paidOnDate", { date }) : t("payments.paid"), method].filter(Boolean).join(" · ");
}

export const ONLINE_PAYMENT_PROVIDERS = ["stripe", "zarinpal"];

type CoachPaymentInfo = { default_currency?: string; online_payment_currencies?: string[] };

let cachedInfo: Promise<CoachPaymentInfo | null> | null = null;

/** The coach's payment settings from /me, fetched once per page load. */
function fetchCoachPaymentInfo(apiPrefix: string, headers: HeadersInit): Promise<CoachPaymentInfo | null> {
  cachedInfo ??= fetch(`${apiPrefix}/me`, { headers })
    .then((r) => (r.ok ? (r.json() as Promise<CoachPaymentInfo>) : null))
    .catch(() => null);
  return cachedInfo;
}

export async function fetchCoachDefaultCurrency(apiPrefix: string, headers: HeadersInit): Promise<string> {
  return (await fetchCoachPaymentInfo(apiPrefix, headers))?.default_currency || "USD";
}

/** Whether clients can pay an invoice in this currency online. "*" covers all but rial and toman. */
export async function fetchCanPayOnline(apiPrefix: string, headers: HeadersInit, currency: string): Promise<boolean> {
  const enabled = (await fetchCoachPaymentInfo(apiPrefix, headers))?.online_payment_currencies ?? [];
  const cur = currency.toUpperCase();
  return enabled.includes(cur === "IRR" || cur === "IRT" ? cur : "*");
}

export function resetCoachDefaultCurrencyCache(): void {
  cachedInfo = null;
}
