import Alert from "@mui/material/Alert";
import AlertTitle from "@mui/material/AlertTitle";
import Button from "@mui/material/Button";
import FormControl from "@mui/material/FormControl";
import InputLabel from "@mui/material/InputLabel";
import MenuItem from "@mui/material/MenuItem";
import Select from "@mui/material/Select";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useInvalidate, useList } from "@refinedev/core";
import { type BaseRecord } from "@refinedev/core";
import { List, useDataGrid } from "@refinedev/mui";
import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { CopyExerciseButton, ExerciseLibraryCards } from "../../components/ExerciseLibraryCards";
import { LibrarySectionNav } from "../../components/layout/LibrarySectionNav";
import { useAppMessage } from "../../lib/useAppMessage";
import { apiPrefix, authHeaders } from "../../lib/api";
import type { ExerciseRecord } from "../../types/exercise";

export function DirectoryExercisesPage() {
  const { t } = useTranslation();
  const message = useAppMessage();
  const invalidate = useInvalidate();
  const [copyingId, setCopyingId] = useState<number | null>(null);
  const [q, setQ] = useState("");
  const [venue, setVenue] = useState<string | undefined>();
  const [category, setCategory] = useState("");
  const [equipment, setEquipment] = useState("");
  const [muscleGroupId, setMuscleGroupId] = useState("");
  const { dataGridProps, setFilters } = useDataGrid({
    resource: "directory-exercises",
    syncWithLocation: true,
  });
  const { data: muscleGroups } = useList<BaseRecord>({
    resource: "directory-muscle-groups",
    pagination: { pageSize: 200, mode: "server" },
  });

  const applyFilters = useCallback(
    (nextQ: string, nextVenue?: string, nextCategory = category, nextEquipment = equipment, nextMuscle = muscleGroupId) => {
      const f: { field: string; operator: "eq"; value: string }[] = [];
      if (nextQ.trim()) f.push({ field: "q", operator: "eq", value: nextQ.trim() });
      // "Home" means anything that works at home, which includes exercises marked for both.
      if (nextVenue) f.push({ field: "venue_compat", operator: "eq", value: nextVenue });
      if (nextCategory) f.push({ field: "category", operator: "eq", value: nextCategory });
      if (nextEquipment) f.push({ field: "equipment", operator: "eq", value: nextEquipment });
      if (nextMuscle) f.push({ field: "muscle_group_id", operator: "eq", value: nextMuscle });
      setFilters(f, "replace");
    },
    [category, equipment, muscleGroupId, setFilters],
  );

  const venueFilterOptions = [
    { value: "home", label: t("library.venueHome") },
    { value: "commercial_gym", label: t("library.venueGym") },
  ];
  const categoryOptions = CATEGORIES.map((c) => ({ value: c, label: t(`library.categories.${c}`) }));
  const equipmentOptions = EQUIPMENT.map((c) => ({ value: c, label: t(`library.equipmentTypes.${c}`) }));

  const copyToMine = useCallback(
    async (id: number) => {
      setCopyingId(id);
      try {
        const res = await fetch(`${apiPrefix}/exercises/from-directory/${id}`, {
          method: "POST",
          headers: authHeaders(),
          body: "{}",
        });
        if (!res.ok) {
          message.error((await res.text()) || t("library.copyExerciseError"));
          return;
        }
        message.success(t("library.copyExerciseSuccess"));
        await invalidate({ resource: "exercises", invalidates: ["list"] });
      } catch {
        message.error(t("library.copyExerciseError"));
      } finally {
        setCopyingId(null);
      }
    },
    [invalidate, message, t],
  );

  const rows = ((dataGridProps.rows ?? []) as BaseRecord[]).map((row) => row as ExerciseRecord);

  return (
    <List title={t("library.exercisesTitle")} breadcrumb={false}>
      <Stack spacing={2} sx={{ width: "100%" }}>
        <LibrarySectionNav />
        <Alert severity="info">
          <AlertTitle>{t("library.catalogIntroTitle")}</AlertTitle>
          {t("library.catalogIntroBody")}
        </Alert>
        <Typography variant="body2" color="text.secondary">
          {t("library.readOnlyHint")}
        </Typography>
        <Stack direction="row" flexWrap="wrap" gap={2} alignItems="flex-start" justifyContent="space-between">
          <Stack direction="row" flexWrap="wrap" gap={1} alignItems="center" sx={{ flex: 1 }}>
            <TextField
              size="small"
              placeholder={t("library.searchCatalog")}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") applyFilters(q, venue);
              }}
              sx={{ maxWidth: 360 }}
            />
            <FilterSelect
              label={t("library.filterCategory")}
              value={category}
              options={categoryOptions}
              onChange={(v) => {
                setCategory(v);
                applyFilters(q, venue, v);
              }}
            />
            <FilterSelect
              label={t("library.filterEquipment")}
              value={equipment}
              options={equipmentOptions}
              onChange={(v) => {
                setEquipment(v);
                applyFilters(q, venue, category, v);
              }}
            />
            <FilterSelect
              label={t("library.filterVenue")}
              value={venue ?? ""}
              options={venueFilterOptions}
              onChange={(v) => {
                setVenue(v || undefined);
                applyFilters(q, v || undefined);
              }}
            />
            <FilterSelect
              label={t("library.filterMuscle")}
              value={muscleGroupId}
              options={(muscleGroups?.data ?? []).map((row) => ({ value: String(row.id), label: String(row.label) }))}
              onChange={(v) => {
                setMuscleGroupId(v);
                applyFilters(q, venue, category, equipment, v);
              }}
            />
            <Button variant="contained" onClick={() => applyFilters(q, venue)}>
              {t("library.search")}
            </Button>
          </Stack>
          <Link to="/exercises">{t("library.goToMyExercises")}</Link>
        </Stack>
        <ExerciseLibraryCards
          rows={rows}
          emptyText={t("library.catalogEmpty")}
          action={(exercise) => (
            <CopyExerciseButton
              disabled={copyingId === Number(exercise.id)}
              onClick={() => void copyToMine(Number(exercise.id))}
            />
          )}
        />
      </Stack>
    </List>
  );
}

const CATEGORIES = ["strength", "core", "cardio", "conditioning", "mobility"] as const;
const EQUIPMENT = ["barbell", "dumbbell", "machine", "cable", "kettlebell", "band", "bodyweight", "cardio_machine", "other"] as const;

function FilterSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
}) {
  const id = `dir-ex-${label.replace(/\W+/g, "-").toLowerCase()}`;
  return (
    <FormControl size="small" sx={{ minWidth: 160 }}>
      <InputLabel id={id}>{label}</InputLabel>
      <Select labelId={id} label={label} value={value} onChange={(e) => onChange(String(e.target.value))}>
        <MenuItem value="">
          <em>—</em>
        </MenuItem>
        {options.map((o) => (
          <MenuItem key={o.value} value={o.value}>
            {o.label}
          </MenuItem>
        ))}
      </Select>
    </FormControl>
  );
}
