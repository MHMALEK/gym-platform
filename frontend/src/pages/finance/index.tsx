import FileDownloadIcon from "@mui/icons-material/FileDownload";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import CircularProgress from "@mui/material/CircularProgress";
import Stack from "@mui/material/Stack";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Typography from "@mui/material/Typography";
import { DatePicker } from "@mui/x-date-pickers/DatePicker";
import dayjs, { type Dayjs } from "dayjs";
import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { apiPrefix, authBearerHeaders } from "../../lib/api";
import { downloadBlob } from "../../lib/downloadBlob";
import { formatMoney } from "../../lib/money";
import { useAppMessage } from "../../lib/useAppMessage";

type Totals = {
  currency: string;
  invoiced: string;
  invoiced_count: number;
  collected: string;
  collected_count: number;
  outstanding: string;
  outstanding_count: number;
  overdue: string;
  overdue_count: number;
};
type Month = { month: string; currency: string; invoiced: string; collected: string };
type Aging = { currency: string; not_due: string; days_0_30: string; days_31_60: string; days_60_plus: string };
type Payment = {
  invoice_id: number;
  reference: string | null;
  client_id: number;
  client_name: string;
  paid_at: string;
  amount: string | null;
  currency: string;
  method: string | null;
};
type Summary = {
  start: string;
  end: string;
  default_currency: string;
  totals: Totals[];
  by_month: Month[];
  aging: Aging[];
  payments: Payment[];
};

type Preset = "this_month" | "last_month" | "ytd" | "custom";

function presetRange(p: Preset): [Dayjs, Dayjs] {
  const today = dayjs();
  if (p === "last_month") {
    const m = today.subtract(1, "month");
    return [m.startOf("month"), m.endOf("month")];
  }
  if (p === "ytd") return [today.startOf("year"), today];
  return [today.startOf("month"), today];
}

export function FinancePage() {
  const { t, i18n } = useTranslation();
  const message = useAppMessage();
  const [preset, setPreset] = useState<Preset>("this_month");
  const [range, setRange] = useState<[Dayjs, Dayjs]>(() => presetRange("this_month"));
  const [data, setData] = useState<Summary | null>(null);
  const [loading, setLoading] = useState(true);
  const [chartCurrency, setChartCurrency] = useState<string | null>(null);
  const loc = i18n.language;
  const money = (v: string | number | null | undefined, cur: string) => formatMoney(v, cur, loc);

  const query = `start=${range[0].format("YYYY-MM-DD")}&end=${range[1].format("YYYY-MM-DD")}`;

  useEffect(() => {
    if (!range[0].isValid() || !range[1].isValid() || range[0].isAfter(range[1])) return;
    let cancelled = false;
    setLoading(true);
    fetch(`${apiPrefix}/finance/summary?${query}`, { headers: authBearerHeaders() })
      .then(async (r) => {
        if (!r.ok) throw new Error(await r.text());
        return (await r.json()) as Summary;
      })
      .then((d) => {
        if (!cancelled) setData(d);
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
  }, [query, range, message]);

  const currencies = useMemo(() => {
    const set = new Set<string>();
    data?.by_month.forEach((m) => set.add(m.currency));
    data?.totals.forEach((x) => set.add(x.currency));
    const list = [...set];
    const home = data?.default_currency;
    return list.sort((a, b) => (a === home ? -1 : b === home ? 1 : a.localeCompare(b)));
  }, [data]);
  const activeCurrency = chartCurrency && currencies.includes(chartCurrency) ? chartCurrency : (currencies[0] ?? null);

  const chartRows = useMemo(() => {
    if (!data || !activeCurrency) return [];
    const months: string[] = [];
    const end = dayjs(data.end);
    for (let i = 11; i >= 0; i--) months.push(end.subtract(i, "month").format("YYYY-MM"));
    return months.map((m) => {
      const row = data.by_month.find((x) => x.month === m && x.currency === activeCurrency);
      return {
        month: dayjs(`${m}-01`).format("MMM YY"),
        invoiced: Number(row?.invoiced ?? 0),
        collected: Number(row?.collected ?? 0),
      };
    });
  }, [data, activeCurrency]);

  const exportCsv = async () => {
    const res = await fetch(`${apiPrefix}/finance/payments.csv?${query}`, { headers: authBearerHeaders() });
    if (!res.ok) {
      message.error(await res.text());
      return;
    }
    downloadBlob(await res.blob(), `payments-${range[0].format("YYYY-MM-DD")}-${range[1].format("YYYY-MM-DD")}.csv`);
  };

  return (
    <Stack spacing={3} sx={{ p: { xs: 1, md: 0 } }}>
      <Stack direction={{ xs: "column", md: "row" }} justifyContent="space-between" gap={2}>
        <Box>
          <Typography variant="h5">{t("finance.title")}</Typography>
          <Typography variant="body2" color="text.secondary">
            {t("finance.intro")}
          </Typography>
        </Box>
        <Button variant="outlined" startIcon={<FileDownloadIcon />} onClick={() => void exportCsv()} sx={{ alignSelf: { md: "flex-start" } }}>
          {t("finance.exportCsv")}
        </Button>
      </Stack>

      <Stack direction={{ xs: "column", sm: "row" }} gap={1.5} alignItems={{ sm: "center" }} flexWrap="wrap">
        <ToggleButtonGroup
          size="small"
          exclusive
          value={preset}
          onChange={(_, v: Preset | null) => {
            if (!v) return;
            setPreset(v);
            if (v !== "custom") setRange(presetRange(v));
          }}
        >
          {(["this_month", "last_month", "ytd", "custom"] as const).map((p) => (
            <ToggleButton key={p} value={p} sx={{ textTransform: "none" }}>
              {t(`finance.presets.${p}`)}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
        {preset === "custom" ? (
          <Stack direction="row" gap={1}>
            <DatePicker label={t("finance.from")} value={range[0]} onChange={(d) => d && setRange([d, range[1]])} slotProps={{ textField: { size: "small" } }} />
            <DatePicker label={t("finance.to")} value={range[1]} onChange={(d) => d && setRange([range[0], d])} slotProps={{ textField: { size: "small" } }} />
          </Stack>
        ) : (
          <Typography variant="body2" color="text.secondary">
            {range[0].format("MMM D, YYYY")} – {range[1].format("MMM D, YYYY")}
          </Typography>
        )}
      </Stack>

      {loading && !data ? (
        <Box sx={{ display: "flex", justifyContent: "center", py: 6 }}>
          <CircularProgress />
        </Box>
      ) : data && data.totals.length === 0 ? (
        <Card variant="outlined">
          <CardContent>
            <Typography color="text.secondary">
              {t("finance.empty")}{" "}
              <RouterLink to="/invoices/create">{t("finance.createInvoice")}</RouterLink>
            </Typography>
          </CardContent>
        </Card>
      ) : data ? (
        <>
          {data.totals.map((x) => (
            <Box key={x.currency}>
              {data.totals.length > 1 ? (
                <Typography variant="overline" color="text.secondary">
                  {x.currency}
                </Typography>
              ) : null}
              <Box sx={{ display: "grid", gridTemplateColumns: { xs: "repeat(2, 1fr)", md: "repeat(4, 1fr)" }, gap: 1.5 }}>
                <Stat label={t("finance.invoiced")} value={money(x.invoiced, x.currency)} sub={t("finance.count", { count: x.invoiced_count })} />
                <Stat label={t("finance.collected")} value={money(x.collected, x.currency)} sub={t("finance.count", { count: x.collected_count })} tone="success" />
                <Stat label={t("finance.outstanding")} value={money(x.outstanding, x.currency)} sub={t("finance.asOfToday")} />
                <Stat label={t("finance.overdue")} value={money(x.overdue, x.currency)} sub={t("finance.count", { count: x.overdue_count })} tone={Number(x.overdue) > 0 ? "error" : undefined} />
              </Box>
            </Box>
          ))}

          <Card variant="outlined">
            <CardContent>
              <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }} flexWrap="wrap" gap={1}>
                <Typography variant="subtitle1" fontWeight={700}>
                  {t("finance.byMonth")}
                </Typography>
                {currencies.length > 1 ? (
                  <ToggleButtonGroup size="small" exclusive value={activeCurrency} onChange={(_, v: string | null) => v && setChartCurrency(v)}>
                    {currencies.map((c) => (
                      <ToggleButton key={c} value={c}>
                        {c}
                      </ToggleButton>
                    ))}
                  </ToggleButtonGroup>
                ) : null}
              </Stack>
              <Box sx={{ width: "100%", height: 260 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartRows} margin={{ top: 8, right: 8, left: 8, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} width={64} />
                    <Tooltip
                      formatter={(v) => money(Number(v ?? 0), activeCurrency ?? "USD")}
                      itemSorter={(item) => (item.dataKey === "invoiced" ? 0 : 1)}
                    />
                    <Legend itemSorter={null} />
                    <Bar dataKey="invoiced" name={t("finance.invoiced")} fill="#8c8c8c" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="collected" name={t("finance.collected")} fill="#2e7d32" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </Box>
            </CardContent>
          </Card>

          {data.aging.length ? (
            <Card variant="outlined">
              <CardContent>
                <Typography variant="subtitle1" fontWeight={700} gutterBottom>
                  {t("finance.aging")}
                </Typography>
                <TableContainer>
                  <Table size="small">
                    <TableHead>
                      <TableRow>
                        <TableCell>{t("finance.currency")}</TableCell>
                        <TableCell align="right">{t("finance.notDue")}</TableCell>
                        <TableCell align="right">{t("finance.days0_30")}</TableCell>
                        <TableCell align="right">{t("finance.days31_60")}</TableCell>
                        <TableCell align="right">{t("finance.days60plus")}</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {data.aging.map((a) => (
                        <TableRow key={a.currency}>
                          <TableCell>{a.currency}</TableCell>
                          <TableCell align="right">{money(a.not_due, a.currency)}</TableCell>
                          <TableCell align="right">{money(a.days_0_30, a.currency)}</TableCell>
                          <TableCell align="right">{money(a.days_31_60, a.currency)}</TableCell>
                          <TableCell align="right">{money(a.days_60_plus, a.currency)}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </TableContainer>
              </CardContent>
            </Card>
          ) : null}

          <Card variant="outlined">
            <CardContent>
              <Typography variant="subtitle1" fontWeight={700} gutterBottom>
                {t("finance.payments")}
              </Typography>
              {data.payments.length === 0 ? (
                <Typography variant="body2" color="text.secondary">
                  {t("finance.noPayments")}
                </Typography>
              ) : (
                <TableContainer>
                  <Table size="small">
                    <TableHead>
                      <TableRow>
                        <TableCell>{t("finance.date")}</TableCell>
                        <TableCell>{t("finance.client")}</TableCell>
                        <TableCell>{t("finance.invoice")}</TableCell>
                        <TableCell>{t("payments.method")}</TableCell>
                        <TableCell align="right">{t("finance.amount")}</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {data.payments.map((p) => (
                        <TableRow key={p.invoice_id}>
                          <TableCell>{dayjs(p.paid_at).format("MMM D, YYYY")}</TableCell>
                          <TableCell>
                            <RouterLink to={`/clients/show/${p.client_id}`}>{p.client_name}</RouterLink>
                          </TableCell>
                          <TableCell>
                            <RouterLink to={`/invoices/edit/${p.invoice_id}`}>{p.reference ?? `#${p.invoice_id}`}</RouterLink>
                          </TableCell>
                          <TableCell>{p.method ? t(`payments.methods.${p.method}`) : t("common.dash")}</TableCell>
                          <TableCell align="right">{money(p.amount, p.currency)}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </TableContainer>
              )}
            </CardContent>
          </Card>
        </>
      ) : null}
    </Stack>
  );
}

function Stat({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: "success" | "error" }) {
  return (
    <Card variant="outlined">
      <CardContent sx={{ py: 1.5, "&:last-child": { pb: 1.5 } }}>
        <Typography variant="caption" color="text.secondary" sx={{ textTransform: "uppercase", letterSpacing: "0.06em", fontWeight: 700 }}>
          {label}
        </Typography>
        <Typography variant="h6" sx={{ fontVariantNumeric: "tabular-nums", color: tone ? `${tone}.main` : undefined }}>
          {value}
        </Typography>
        {sub ? (
          <Typography variant="caption" color="text.secondary">
            {sub}
          </Typography>
        ) : null}
      </CardContent>
    </Card>
  );
}
