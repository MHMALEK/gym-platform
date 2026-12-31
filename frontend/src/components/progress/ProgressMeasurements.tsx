import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import EditOutlinedIcon from "@mui/icons-material/EditOutlined";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import IconButton from "@mui/material/IconButton";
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
import { useTheme } from "@mui/material/styles";
import dayjs from "dayjs";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { MEASUREMENTS, type Measurement, type ProgressEntry } from "../../lib/progressApi";

const PAGE = 10;
const day = (d: string | number) => dayjs(d).format("MMM D, YYYY");
const round = (n: number) => Math.round(n * 100) / 100;

type Props = {
  /** Newest first, as the API returns them. */
  entries: ProgressEntry[];
  onEdit?: (entry: ProgressEntry) => void;
  onDelete?: (entry: ProgressEntry) => void;
};

/** One measurement over time, with every logged value in the table below it. */
export function ProgressMeasurements({ entries, onEdit, onDelete }: Props) {
  const { t } = useTranslation();
  const theme = useTheme();
  const [picked, setPicked] = useState<Measurement | null>(null);
  const [showAll, setShowAll] = useState(false);

  const used = useMemo(() => MEASUREMENTS.filter((m) => entries.some((e) => e[m] != null)), [entries]);
  const metric = picked && used.includes(picked) ? picked : used[0];
  const points = useMemo(
    () =>
      metric
        ? entries
            .filter((e) => e[metric] != null)
            .map((e) => ({ at: dayjs(e.recorded_on).valueOf(), value: e[metric] as number }))
            .reverse()
        : [],
    [entries, metric],
  );
  if (!metric) return null;

  const unit = t(`progress.units.${metric}`);
  const last = points[points.length - 1];
  const change = round(last.value - points[0].value);
  const rows = showAll ? entries : entries.slice(0, PAGE);
  const hasNotes = entries.some((e) => e.notes);
  const tick = { fontSize: 11, fill: theme.palette.text.secondary };

  return (
    <Card variant="outlined">
      <CardContent>
        <Box sx={{ overflowX: "auto", mb: 2 }}>
          <ToggleButtonGroup
            exclusive
            size="small"
            value={metric}
            onChange={(_, v: Measurement | null) => v && setPicked(v)}
            aria-label={t("progress.chooseMeasurement")}
          >
            {used.map((m) => (
              <ToggleButton key={m} value={m} sx={{ textTransform: "none", whiteSpace: "nowrap" }}>
                {t(`progress.fields.${m}`)}
              </ToggleButton>
            ))}
          </ToggleButtonGroup>
        </Box>

        <Typography variant="body2" color="text.secondary">
          {t("progress.latest", { date: day(last.at) })}
        </Typography>
        <Typography variant="h4" fontWeight={700}>
          <bdi>
            {last.value} {unit}
          </bdi>
        </Typography>
        {points.length > 1 ? (
          <Typography variant="body2" color="text.secondary">
            {t("progress.changeSince", {
              change: `\u2066${change > 0 ? "+" : ""}${change}\u2069 ${unit}`,
              date: day(points[0].at),
            })}
          </Typography>
        ) : (
          <Typography variant="body2" color="text.secondary">
            {t("progress.oneValueHint")}
          </Typography>
        )}

        {points.length > 1 ? (
          <Box dir="ltr" sx={{ width: "100%", height: 220, mt: 2 }}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={points} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke={theme.palette.divider} />
                <XAxis
                  dataKey="at"
                  type="number"
                  scale="time"
                  domain={["dataMin", "dataMax"]}
                  tickFormatter={(v: number) => dayjs(v).format("MMM D")}
                  tick={tick}
                  tickLine={false}
                  axisLine={{ stroke: theme.palette.divider }}
                  minTickGap={32}
                />
                <YAxis
                  domain={["auto", "auto"]}
                  tick={tick}
                  tickLine={false}
                  axisLine={false}
                  width={44}
                />
                <Tooltip
                  labelFormatter={(v: number) => day(v)}
                  formatter={(v: number) => [`${v} ${unit}`, t(`progress.fields.${metric}`)]}
                  contentStyle={{
                    background: theme.palette.background.paper,
                    border: `1px solid ${theme.palette.divider}`,
                    borderRadius: 8,
                  }}
                  itemStyle={{ color: theme.palette.text.primary }}
                />
                <Line
                  dataKey="value"
                  type="linear"
                  stroke={theme.palette.primary.main}
                  strokeWidth={2}
                  dot={{ r: 4, fill: theme.palette.primary.main, stroke: theme.palette.background.paper, strokeWidth: 2 }}
                  activeDot={{ r: 6 }}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </Box>
        ) : null}

        <TableContainer sx={{ mt: 2 }}>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>{t("progress.date")}</TableCell>
                {onEdit ? <TableCell /> : null}
                {used.map((m) => (
                  <TableCell key={m} sx={{ whiteSpace: "nowrap" }}>
                    {t(`progress.fields.${m}`)}
                  </TableCell>
                ))}
                {hasNotes ? <TableCell>{t("progress.notes")}</TableCell> : null}
              </TableRow>
            </TableHead>
            <TableBody>
              {rows.map((e) => (
                <TableRow key={e.id}>
                  <TableCell sx={{ whiteSpace: "nowrap" }}>{day(e.recorded_on)}</TableCell>
                  {onEdit ? (
                    <TableCell sx={{ whiteSpace: "nowrap" }}>
                      <IconButton
                        size="small"
                        aria-label={t("progress.editEntry", { date: day(e.recorded_on) })}
                        onClick={() => onEdit(e)}
                      >
                        <EditOutlinedIcon fontSize="small" />
                      </IconButton>
                      <IconButton
                        size="small"
                        aria-label={t("progress.deleteEntry", { date: day(e.recorded_on) })}
                        onClick={() => onDelete?.(e)}
                      >
                        <DeleteOutlineIcon fontSize="small" />
                      </IconButton>
                    </TableCell>
                  ) : null}
                  {used.map((m) => (
                    <TableCell key={m}>{e[m] ?? t("common.dash")}</TableCell>
                  ))}
                  {hasNotes ? (
                    <TableCell sx={{ minWidth: 120, whiteSpace: "pre-wrap" }}>{e.notes ?? ""}</TableCell>
                  ) : null}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
        {entries.length > PAGE && !showAll ? (
          <Stack alignItems="center" sx={{ mt: 1 }}>
            <Button size="small" onClick={() => setShowAll(true)}>
              {t("progress.showAll", { count: entries.length })}
            </Button>
          </Stack>
        ) : null}
      </CardContent>
    </Card>
  );
}
