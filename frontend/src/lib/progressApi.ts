import { apiPrefix, authBearerHeaders, authHeaders, httpErrorFromResponse } from "./api";
import type { ClientMe } from "./authApi";

export const MEASUREMENTS = [
  "weight_kg",
  "waist_cm",
  "chest_cm",
  "hips_cm",
  "arm_cm",
  "thigh_cm",
  "body_fat_pct",
] as const;
export type Measurement = (typeof MEASUREMENTS)[number];

export const PHOTO_POSES = ["front", "side", "back", "other"] as const;
export type PhotoPose = (typeof PHOTO_POSES)[number];

export type ProgressEntry = { id: number; recorded_on: string; notes: string | null } & Record<
  Measurement,
  number | null
>;
export type ProgressEntryInput = Omit<ProgressEntry, "id">;
export type ProgressPhoto = { id: number; taken_on: string; pose: PhotoPose };
export type ClientProgress = { entries: ProgressEntry[]; photos: ProgressPhoto[]; photos_enabled: boolean };

/** Whose progress to read: the signed-in client's own, or one of the coach's clients. */
export const OWN_PROGRESS = "/client/progress";
export const coachProgressPath = (clientId: number) => `/clients/${clientId}/progress`;

async function send(path: string, init?: RequestInit): Promise<Response> {
  const res = await fetch(`${apiPrefix}${path}`, { headers: authHeaders(), ...init });
  if (!res.ok) throw httpErrorFromResponse(res, await res.text());
  return res;
}

export async function apiProgress(source: string): Promise<ClientProgress> {
  return (await send(source)).json();
}

/** Photos have no URL of their own; every view is an authenticated request. */
export async function apiProgressPhotoImage(source: string, id: number, signal?: AbortSignal): Promise<Blob> {
  return (await send(`${source}/photos/${id}/image`, { headers: authBearerHeaders(), signal })).blob();
}

export async function apiSaveProgressEntry(body: ProgressEntryInput, id?: number): Promise<void> {
  await send(`${OWN_PROGRESS}/entries${id == null ? "" : `/${id}`}`, {
    method: id == null ? "POST" : "PATCH",
    body: JSON.stringify(body),
  });
}

export async function apiDeleteProgressEntry(id: number): Promise<void> {
  await send(`${OWN_PROGRESS}/entries/${id}`, { method: "DELETE" });
}

export async function apiUploadProgressPhoto(file: Blob, takenOn: string, pose: PhotoPose): Promise<void> {
  const form = new FormData();
  form.append("taken_on", takenOn);
  form.append("pose", pose);
  form.append("file", file, "photo.jpg");
  await send(`${OWN_PROGRESS}/photos`, { method: "POST", headers: authBearerHeaders(), body: form });
}

export async function apiDeleteProgressPhoto(id: number): Promise<void> {
  await send(`${OWN_PROGRESS}/photos/${id}`, { method: "DELETE" });
}

export type ClientProfileInput = {
  name: string;
  phone: string | null;
  height_cm: number | null;
  goal: string | null;
};

export async function apiUpdateClientMe(body: ClientProfileInput): Promise<ClientMe> {
  return (await send("/client/me", { method: "PATCH", body: JSON.stringify(body) })).json();
}
