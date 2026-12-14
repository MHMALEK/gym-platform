import { dietMealsFromApi, normalizeDietMealsForApi, normalizeTargetsForApi, targetsFromApi } from "./nutritionTotals";

export type NutritionTemplateCoachingPartial = {
  diet_meals: ReturnType<typeof normalizeDietMealsForApi>;
  diet_targets: ReturnType<typeof normalizeTargetsForApi>;
};

export async function fetchNutritionTemplateCoachingPartial(
  apiBase: string,
  getHeaders: () => HeadersInit,
  templateId: number,
): Promise<{ ok: true; partial: NutritionTemplateCoachingPartial } | { ok: false; message: string }> {
  const res = await fetch(`${apiBase}/nutrition-templates/${templateId}`, {
    headers: getHeaders(),
  });
  if (!res.ok) {
    return { ok: false, message: await res.text() };
  }
  const json = (await res.json()) as { meals?: unknown[]; targets?: unknown };
  const diet_meals = normalizeDietMealsForApi(dietMealsFromApi(json.meals ?? []));
  const diet_targets = normalizeTargetsForApi(targetsFromApi(json.targets));
  return { ok: true, partial: { diet_meals, diet_targets } };
}

export async function putClientCoachingPlans(
  clientId: number,
  body: Record<string, unknown>,
  apiBase: string,
  getHeaders: () => HeadersInit,
): Promise<{ ok: true } | { ok: false; message: string }> {
  const put = await fetch(`${apiBase}/clients/${clientId}/coaching-plans`, {
    method: "PUT",
    headers: getHeaders(),
    body: JSON.stringify(body),
  });
  if (!put.ok) {
    return { ok: false, message: await put.text() };
  }
  return { ok: true };
}

/** Clears workout template link and structured workout content for this client. */
export async function clearClientWorkoutAssignment(
  clientId: number,
  apiBase: string,
  getHeaders: () => HeadersInit,
): Promise<{ ok: true } | { ok: false; message: string }> {
  return putClientCoachingPlans(
    clientId,
    {
      assigned_training_plan_id: null,
      workout_items: [],
      workout_rich_html: null,
      program_venue: "mixed",
    },
    apiBase,
    getHeaders,
  );
}

/** Clears nutrition template link and structured meals for this client. */
export async function clearClientNutritionAssignment(
  clientId: number,
  apiBase: string,
  getHeaders: () => HeadersInit,
): Promise<{ ok: true } | { ok: false; message: string }> {
  return putClientCoachingPlans(
    clientId,
    {
      assigned_nutrition_template_id: null,
      diet_meals: [],
      diet_targets: null,
    },
    apiBase,
    getHeaders,
  );
}

/**
 * Applies a saved workout (all days, overview, venue) to clients and links the
 * plan, so later plan edits can be synced to them. Does not touch nutrition.
 */
export async function assignTrainingPlanToClients(
  trainingPlanId: number,
  clientIds: number[],
  apiBase: string,
  getHeaders: () => HeadersInit,
): Promise<{ ok: true } | { ok: false; message: string }> {
  if (clientIds.length === 0) return { ok: true };
  const res = await fetch(`${apiBase}/training-plans/${trainingPlanId}/assign`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify({ client_ids: clientIds }),
  });
  if (!res.ok) return { ok: false, message: await res.text() };
  return { ok: true };
}

export type PlanAssignment = { client_id: number; client_name: string; edited: boolean };

export async function fetchPlanAssignments(
  trainingPlanId: number,
  apiBase: string,
  getHeaders: () => HeadersInit,
): Promise<PlanAssignment[]> {
  const res = await fetch(`${apiBase}/training-plans/${trainingPlanId}/assignments`, { headers: getHeaders() });
  if (!res.ok) return [];
  return (await res.json()) as PlanAssignment[];
}

export async function syncPlanToClients(
  trainingPlanId: number,
  body: { client_ids?: number[]; include_edited?: boolean },
  apiBase: string,
  getHeaders: () => HeadersInit,
): Promise<{ ok: true; updated: number[]; skipped_edited: number[] } | { ok: false; message: string }> {
  const res = await fetch(`${apiBase}/training-plans/${trainingPlanId}/sync`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify(body),
  });
  if (!res.ok) return { ok: false, message: await res.text() };
  const data = (await res.json()) as { updated: number[]; skipped_edited: number[] };
  return { ok: true, ...data };
}

/** Applies template meals to clients. Does not change workout content. */
export async function assignNutritionTemplateToClients(
  templateId: number,
  clientIds: number[],
  apiBase: string,
  getHeaders: () => HeadersInit,
): Promise<{ ok: true } | { ok: false; message: string }> {
  if (clientIds.length === 0) return { ok: true };
  const loaded = await fetchNutritionTemplateCoachingPartial(apiBase, getHeaders, templateId);
  if (!loaded.ok) return loaded;
  const body: Record<string, unknown> = {
    diet_meals: loaded.partial.diet_meals,
    diet_targets: loaded.partial.diet_targets,
    assigned_nutrition_template_id: templateId,
  };
  for (const clientId of clientIds) {
    const r = await putClientCoachingPlans(clientId, body, apiBase, getHeaders);
    if (!r.ok) return r;
  }
  return { ok: true };
}
