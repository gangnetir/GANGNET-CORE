export type ApiError = { detail?: string };

const API = "/api/v1";

export async function api<T>(
  path: string,
  token?: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`${API}${path}`, { ...init, headers });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = typeof payload.detail === "string" ? payload.detail : `خطای سرور: ${response.status}`;
    throw new Error(message);
  }
  return payload as T;
}

export const post = <T = unknown>(path: string, body: unknown, token?: string): Promise<T> =>
  api<T>(path, token, { method: "POST", body: JSON.stringify(body) });

export const patch = <T = unknown>(path: string, body: unknown, token?: string): Promise<T> =>
  api<T>(path, token, { method: "PATCH", body: JSON.stringify(body) });

export const put = <T = unknown>(path: string, body: unknown, token?: string): Promise<T> =>
  api<T>(path, token, { method: "PUT", body: JSON.stringify(body) });
