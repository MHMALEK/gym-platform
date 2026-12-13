import type { ExerciseMediaItemDTO, MediaAssetDTO, MediaRole } from "../types/media";
import { apiPrefix, authBearerHeaders, authHeaders, httpErrorFromResponse } from "./api";
import { accessToken } from "./supabase";
import { registerRemoteMedia as registerRemoteMediaRequest } from "./mediaRegisterApi";

export type { ExerciseMediaItemDTO, MediaAssetDTO, MediaRole } from "../types/media";

async function parseErr(res: Response): Promise<never> {
  const t = await res.text();
  throw httpErrorFromResponse(res, t);
}

/** Use for <img src> / <video src> in the browser (dev proxy serves /uploads). */
export function mediaSrc(publicUrl: string): string {
  if (publicUrl.startsWith("http://") || publicUrl.startsWith("https://")) {
    return publicUrl;
  }
  return publicUrl;
}

type StorageConfig = { direct_upload: boolean; max_bytes: number };
let storageConfig: Promise<StorageConfig> | null = null;

function getStorageConfig(): Promise<StorageConfig> {
  storageConfig ??= fetch(`${apiPrefix}/media/config`, { headers: authBearerHeaders() })
    .then(async (res) => (res.ok ? ((await res.json()) as StorageConfig) : parseErr(res)))
    .catch((e: unknown) => {
      storageConfig = null;
      throw e;
    });
  return storageConfig;
}

/**
 * Upload a file and register it as a media asset. With Supabase Storage configured the browser
 * uploads directly with a signed URL (no API body size limit); otherwise the API stores it on disk.
 */
export async function uploadMediaFile(file: File): Promise<MediaAssetDTO> {
  const config = await getStorageConfig();
  if (config.direct_upload) return uploadDirect(file, config);
  return uploadToApi(file);
}

async function uploadDirect(file: File, config: StorageConfig): Promise<MediaAssetDTO> {
  if (file.size > config.max_bytes) {
    throw new Error(`File is too large (max ${Math.round(config.max_bytes / 1024 / 1024)} MB)`);
  }
  const signed = await fetch(`${apiPrefix}/media/upload-url`, {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({ content_type: file.type, byte_size: file.size }),
  });
  if (!signed.ok) await parseErr(signed);
  const { upload_url, path } = (await signed.json()) as { upload_url: string; path: string };

  const put = await fetch(upload_url, {
    method: "PUT",
    headers: { "Content-Type": file.type, "x-upsert": "false" },
    body: file,
  });
  if (!put.ok) await parseErr(put);

  const done = await fetch(`${apiPrefix}/media/complete`, {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({ path, original_filename: file.name }),
  });
  if (!done.ok) await parseErr(done);
  return done.json() as Promise<MediaAssetDTO>;
}

async function uploadToApi(file: File): Promise<MediaAssetDTO> {
  const token = accessToken();
  const fd = new FormData();
  fd.append("file", file);
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`${apiPrefix}/media/upload`, {
    method: "POST",
    headers,
    body: fd,
  });
  if (!res.ok) await parseErr(res);
  return res.json() as Promise<MediaAssetDTO>;
}

export async function registerRemoteMedia(body: {
  storage_provider: "external" | "s3";
  public_url: string;
  content_type: string;
  byte_size?: number;
  original_filename?: string | null;
}): Promise<MediaAssetDTO> {
  return registerRemoteMediaRequest(body);
}

export async function listExerciseMedia(exerciseId: number | string): Promise<ExerciseMediaItemDTO[]> {
  const res = await fetch(`${apiPrefix}/exercises/${exerciseId}/media`, {
    headers: authBearerHeaders(),
  });
  if (!res.ok) await parseErr(res);
  return res.json() as Promise<ExerciseMediaItemDTO[]>;
}

export async function linkMediaToExercise(
  exerciseId: number | string,
  payload: { media_asset_id: number; role?: MediaRole; sort_order?: number | null },
): Promise<ExerciseMediaItemDTO> {
  const res = await fetch(`${apiPrefix}/exercises/${exerciseId}/media`, {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify({
      media_asset_id: payload.media_asset_id,
      role: payload.role ?? "gallery",
      sort_order: payload.sort_order ?? undefined,
    }),
  });
  if (!res.ok) await parseErr(res);
  return res.json() as Promise<ExerciseMediaItemDTO>;
}

export async function patchExerciseMediaLink(
  exerciseId: number | string,
  linkId: number,
  role: MediaRole,
): Promise<ExerciseMediaItemDTO> {
  const res = await fetch(`${apiPrefix}/exercises/${exerciseId}/media/${linkId}`, {
    method: "PATCH",
    headers: authHeaders(),
    body: JSON.stringify({ role }),
  });
  if (!res.ok) await parseErr(res);
  return res.json() as Promise<ExerciseMediaItemDTO>;
}

export async function reorderExerciseMedia(
  exerciseId: number | string,
  orderedLinkIds: number[],
): Promise<ExerciseMediaItemDTO[]> {
  const res = await fetch(`${apiPrefix}/exercises/${exerciseId}/media/order`, {
    method: "PUT",
    headers: authHeaders(),
    body: JSON.stringify({ ordered_link_ids: orderedLinkIds }),
  });
  if (!res.ok) await parseErr(res);
  return res.json() as Promise<ExerciseMediaItemDTO[]>;
}

export async function unlinkExerciseMedia(exerciseId: number | string, linkId: number): Promise<void> {
  const res = await fetch(`${apiPrefix}/exercises/${exerciseId}/media/${linkId}`, {
    method: "DELETE",
    headers: authBearerHeaders(),
  });
  if (!res.ok) await parseErr(res);
}
