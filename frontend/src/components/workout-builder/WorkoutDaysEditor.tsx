import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import ListItemIcon from "@mui/material/ListItemIcon";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import { ArrowLeft, ArrowRight, Copy, MoreVertical, Plus, Trash2 } from "lucide-react";
import { forwardRef, useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { apiPrefix, authHeaders } from "../../lib/api";
import { newLocalId, normalizeWorkoutLinesForApi, type WorkoutLine } from "../../lib/workoutLineModel";
import { useAppMessage } from "../../lib/useAppMessage";
import { WorkoutItemsEditor } from "../WorkoutItemsEditor";
import type { WorkoutItemsEditorHandle, WorkoutItemsEditorProps } from "./types";

export type PlanDay = { title: string; notes: string | null };

export const MAX_DAYS = 14;

type Props = Omit<WorkoutItemsEditorProps, "initialItems" | "onChange" | "expandForSave"> & {
  initialItems: WorkoutLine[];
  initialDays: PlanDay[];
  /** Whole program after any change (all days). */
  onChange?: (items: WorkoutLine[]) => void;
  onDaysChange?: (days: PlanDay[]) => void;
};

const dayOf = (l: WorkoutLine) => l.day_index ?? 0;

/** Pad so every referenced day exists, and always at least one day. */
function completeDays(days: PlanDay[], lines: WorkoutLine[]): PlanDay[] {
  const needed = Math.max(1, days.length, ...lines.map((l) => dayOf(l) + 1));
  return Array.from({ length: needed }, (_, i) => days[i] ?? { title: "", notes: null });
}

function withDay(lines: WorkoutLine[], day: number): WorkoutLine[] {
  return lines.map((l) => ({ ...l, day_index: day }));
}

/** All rows ordered by day, with `day` replaced by `dayLines`. */
function mergeDay(all: WorkoutLine[], day: number, dayLines: WorkoutLine[]): WorkoutLine[] {
  const before = all.filter((l) => dayOf(l) < day);
  const after = all.filter((l) => dayOf(l) > day);
  return [...before, ...withDay(dayLines, day), ...after];
}

/** Renumber day_index after days were reordered or removed. `map[old] = new` (or -1 to drop). */
function remapDays(all: WorkoutLine[], map: number[]): WorkoutLine[] {
  return all
    .filter((l) => (map[dayOf(l)] ?? -1) >= 0)
    .map((l) => ({ ...l, day_index: map[dayOf(l)] }))
    .sort((a, b) => dayOf(a) - dayOf(b));
}

/**
 * Multi-day wrapper around WorkoutItemsEditor: one tab per training day with
 * title and coach notes, and add / duplicate / reorder / delete for days. The
 * inner editor edits one day at a time; saves always send the whole program.
 */
export const WorkoutDaysEditor = forwardRef<WorkoutItemsEditorHandle, Props>(function WorkoutDaysEditor(
  { initialItems, initialDays, onChange, onDaysChange, ...editorProps },
  ref,
) {
  const { t } = useTranslation();
  const message = useAppMessage();
  const { mode, planId } = editorProps;
  const persistToPlan = mode === "training-plan" && Boolean(planId);

  const allRef = useRef<WorkoutLine[]>(initialItems);
  const [days, setDays] = useState<PlanDay[]>(() => completeDays(initialDays, initialItems));
  const [selected, setSelected] = useState(0);
  // Identity only changes when the visible day must be reloaded into the inner editor.
  const [dayItems, setDayItems] = useState<WorkoutLine[]>(() => initialItems.filter((l) => dayOf(l) === 0));
  const innerRef = useRef<WorkoutItemsEditorHandle>(null);
  const [menuAnchor, setMenuAnchor] = useState<HTMLElement | null>(null);
  const daysSaveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    // Parents often feed our own onChange output straight back in; that is not a new plan.
    if (initialItems === allRef.current) return;
    allRef.current = initialItems;
    setDays(completeDays(initialDays, initialItems));
    setSelected(0);
    setDayItems(initialItems.filter((l) => dayOf(l) === 0));
    // Reload only when the parent loads a different plan, not on our own echoes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialItems]);

  useEffect(() => () => {
    if (daysSaveTimer.current) clearTimeout(daysSaveTimer.current);
  }, []);

  const saveDays = useCallback(
    (next: PlanDay[], delay = 700) => {
      if (!persistToPlan) return;
      if (daysSaveTimer.current) clearTimeout(daysSaveTimer.current);
      daysSaveTimer.current = setTimeout(async () => {
        const res = await fetch(`${apiPrefix}/training-plans/${planId}`, {
          method: "PATCH",
          headers: authHeaders(),
          body: JSON.stringify({ days: next }),
        });
        if (!res.ok) message.error(await res.text());
      }, delay);
    },
    [message, persistToPlan, planId],
  );

  const saveItems = useCallback(
    async (all: WorkoutLine[]) => {
      if (!persistToPlan) return;
      const res = await fetch(`${apiPrefix}/training-plans/${planId}/items`, {
        method: "PUT",
        headers: authHeaders(),
        body: JSON.stringify(normalizeWorkoutLinesForApi(all)),
      });
      if (!res.ok) message.error(await res.text());
    },
    [message, persistToPlan, planId],
  );

  const commitDays = useCallback(
    (next: PlanDay[], delay?: number) => {
      setDays(next);
      onDaysChange?.(next);
      saveDays(next, delay);
    },
    [onDaysChange, saveDays],
  );

  const commitAll = useCallback(
    (all: WorkoutLine[], showDay: number) => {
      allRef.current = all;
      onChange?.(all);
      setSelected(showDay);
      setDayItems(all.filter((l) => dayOf(l) === showDay));
    },
    [onChange],
  );

  const selectedRef = useRef(selected);
  selectedRef.current = selected;

  const handleDayChange = useCallback(
    (dayLines: WorkoutLine[]) => {
      const all = mergeDay(allRef.current, selectedRef.current, dayLines);
      allRef.current = all;
      onChange?.(all);
    },
    [onChange],
  );

  const expandForSave = useCallback(
    (dayLines: WorkoutLine[]) => mergeDay(allRef.current, selectedRef.current, dayLines),
    [],
  );

  useImperativeHandle(
    ref,
    () => ({
      openAddExercise: () => innerRef.current?.openAddExercise(),
      openAddGroup: () => innerRef.current?.openAddGroup(),
      replaceItems: (next: WorkoutLine[], draftDays?: PlanDay[]) => {
        const nextDays = completeDays(draftDays?.length ? draftDays : [], next);
        commitDays(nextDays, 0);
        commitAll(next, 0);
        void saveItems(next);
      },
    }),
    [commitAll, commitDays, saveItems],
  );

  const dayCounts = useMemo(() => {
    const counts = days.map(() => 0);
    for (const l of allRef.current) if (l.row_type !== "set") counts[dayOf(l)] = (counts[dayOf(l)] ?? 0) + 1;
    return counts;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [days, dayItems]);

  const dayLabel = (i: number) => days[i]?.title?.trim() || t("workouts.days.defaultTitle", { n: i + 1 });

  const addDay = () => {
    if (days.length >= MAX_DAYS) return;
    const next = [...days, { title: "", notes: null }];
    commitDays(next, 0);
    commitAll(allRef.current, next.length - 1);
  };

  const duplicateDay = () => {
    if (days.length >= MAX_DAYS) return;
    const src = selected;
    const copy = withDay(
      allRef.current
        .filter((l) => dayOf(l) === src)
        .map((l) => ({ ...l, localId: newLocalId() })),
      days.length,
    );
    // Block and exercise-instance ids must stay unique within the plan.
    const idMap = new Map<string, string>();
    const fresh = (id: string | null) => {
      if (!id) return id;
      if (!idMap.has(id)) idMap.set(id, newLocalId());
      return idMap.get(id)!;
    };
    const copied = copy.map((l) => ({ ...l, block_id: fresh(l.block_id), exercise_instance_id: fresh(l.exercise_instance_id) }));
    const title = days[src]?.title?.trim();
    const nextDays = [...days, { title: title ? t("workouts.days.copyOf", { title }) : "", notes: days[src]?.notes ?? null }];
    const all = [...allRef.current, ...copied];
    commitDays(nextDays, 0);
    commitAll(all, nextDays.length - 1);
    void saveItems(all);
  };

  const moveDay = (dir: -1 | 1) => {
    const target = selected + dir;
    if (target < 0 || target >= days.length) return;
    const map = days.map((_, i) => (i === selected ? target : i === target ? selected : i));
    const nextDays = [...days];
    [nextDays[selected], nextDays[target]] = [nextDays[target], nextDays[selected]];
    const all = remapDays(allRef.current, map);
    commitDays(nextDays, 0);
    commitAll(all, target);
    void saveItems(all);
  };

  const deleteDay = () => {
    if (days.length <= 1) return;
    const count = dayCounts[selected] ?? 0;
    if (count > 0 && !window.confirm(t("workouts.days.confirmDelete", { title: dayLabel(selected), count }))) return;
    const map = days.map((_, i) => (i === selected ? -1 : i > selected ? i - 1 : i));
    const nextDays = days.filter((_, i) => i !== selected);
    const all = remapDays(allRef.current, map);
    commitDays(nextDays, 0);
    commitAll(all, Math.max(0, selected - 1));
    void saveItems(all);
  };

  const updateSelectedDay = (patch: Partial<PlanDay>) => {
    const next = days.map((d, i) => (i === selected ? { ...d, ...patch } : d));
    commitDays(next);
  };

  return (
    <Box>
      <Stack direction="row" alignItems="center" spacing={1} sx={{ borderBottom: 1, borderColor: "divider", mb: 2 }}>
        <Tabs
          value={Math.min(selected, days.length - 1)}
          onChange={(_, v: number) => {
            // The day's editor unmounts (dropping its pending auto-save), so persist the merged program now.
            void saveItems(allRef.current);
            commitAll(allRef.current, v);
          }}
          variant="scrollable"
          scrollButtons="auto"
          sx={{ flex: 1, minWidth: 0 }}
        >
          {days.map((_, i) => (
            <Tab
              key={i}
              value={i}
              label={`${dayLabel(i)}${dayCounts[i] ? ` · ${dayCounts[i]}` : ""}`}
              sx={{ textTransform: "none", fontWeight: 700 }}
            />
          ))}
        </Tabs>
        <Tooltip title={days.length >= MAX_DAYS ? t("workouts.days.max", { n: MAX_DAYS }) : ""}>
          <span>
            <Button size="small" startIcon={<Plus size={16} />} onClick={addDay} disabled={days.length >= MAX_DAYS}>
              {t("workouts.days.add")}
            </Button>
          </span>
        </Tooltip>
        <IconButton size="small" aria-label={t("workouts.days.actions")} onClick={(e) => setMenuAnchor(e.currentTarget)}>
          <MoreVertical size={18} />
        </IconButton>
        <Menu anchorEl={menuAnchor} open={Boolean(menuAnchor)} onClose={() => setMenuAnchor(null)}>
          <MenuItem onClick={() => { setMenuAnchor(null); duplicateDay(); }} disabled={days.length >= MAX_DAYS}>
            <ListItemIcon><Copy size={16} /></ListItemIcon>
            {t("workouts.days.duplicate")}
          </MenuItem>
          <MenuItem onClick={() => { setMenuAnchor(null); moveDay(-1); }} disabled={selected === 0}>
            <ListItemIcon><ArrowLeft size={16} /></ListItemIcon>
            {t("workouts.days.moveEarlier")}
          </MenuItem>
          <MenuItem onClick={() => { setMenuAnchor(null); moveDay(1); }} disabled={selected >= days.length - 1}>
            <ListItemIcon><ArrowRight size={16} /></ListItemIcon>
            {t("workouts.days.moveLater")}
          </MenuItem>
          <MenuItem onClick={() => { setMenuAnchor(null); deleteDay(); }} disabled={days.length <= 1} sx={{ color: "error.main" }}>
            <ListItemIcon sx={{ color: "inherit" }}><Trash2 size={16} /></ListItemIcon>
            {t("workouts.days.delete")}
          </MenuItem>
        </Menu>
      </Stack>

      <Stack direction={{ xs: "column", md: "row" }} spacing={2} sx={{ mb: 2 }}>
        <TextField
          key={`title-${selected}-${days.length}`}
          label={t("workouts.days.title")}
          placeholder={t("workouts.days.titlePlaceholder", { n: selected + 1 })}
          defaultValue={days[selected]?.title ?? ""}
          onChange={(e) => updateSelectedDay({ title: e.target.value })}
          inputProps={{ maxLength: 120 }}
          size="small"
          sx={{ minWidth: { md: 260 } }}
        />
        <TextField
          key={`notes-${selected}-${days.length}`}
          label={t("workouts.days.notes")}
          placeholder={t("workouts.days.notesPlaceholder")}
          defaultValue={days[selected]?.notes ?? ""}
          onChange={(e) => updateSelectedDay({ notes: e.target.value || null })}
          inputProps={{ maxLength: 4000 }}
          size="small"
          multiline
          maxRows={4}
          fullWidth
        />
      </Stack>

      <WorkoutItemsEditor
        key={selected}
        ref={innerRef}
        {...editorProps}
        initialItems={dayItems}
        onChange={handleDayChange}
        expandForSave={expandForSave}
      />
    </Box>
  );
});
