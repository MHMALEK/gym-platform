import { apiPrefix, authHeaders, httpErrorFromResponse } from "./api";

export type PortalAccess = {
  connected: boolean;
  account_email: string | null;
  invite_code: string | null;
  /** UTC, without a zone suffix. */
  invite_expires_at: string | null;
};

async function send(path: string, init?: RequestInit): Promise<PortalAccess> {
  const res = await fetch(`${apiPrefix}/clients/${path}`, { headers: authHeaders(), ...init });
  if (!res.ok) throw httpErrorFromResponse(res, await res.text());
  return res.json();
}

export const apiPortalAccess = (clientId: number) => send(`${clientId}/portal-access`);

/** Returns the current link unless `renew`, which replaces it. */
export const apiCreateClientInvite = (clientId: number, renew = false) =>
  send(`${clientId}/invite`, { method: "POST", body: JSON.stringify({ renew }) });

export const apiDisconnectClientAccount = (clientId: number) => send(`${clientId}/account`, { method: "DELETE" });
