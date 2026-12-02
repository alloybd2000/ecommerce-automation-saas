// The portal API, on the portal's own origin (/api). The session is an HTTP-only
// cookie the browser sends automatically; state-changing calls also send the CSRF token.

/** The logged-in operator and this session's CSRF token. */
export type Me = {
  id: string;
  display_name: string;
  csrf_token: string;
};

export type ChannelStatus = "ok" | "bot_not_admin" | "unreachable";

/** A destination channel: a Telegram channel of the operator's where the bot publishes. */
export type Channel = {
  id: string;
  chat_id: number;
  title: string;
  username: string | null;
  status: ChannelStatus;
  last_checked_at: string;
};

export type ConnectionStatus = "active" | "expired" | "not_connected";

/** A merchant connection: status and details only; the cookies never come back. */
export type Connection = {
  merchant: string;
  name: string;
  status: ConnectionStatus;
  connected_at: string | null;
  last_verified_at: string | null;
  /** When the 6-hourly session check last found it working. */
  last_checked_at: string | null;
  /** When it was found expired (null while active). */
  expired_at: string | null;
  last_error: string | null;
  credential_form: { label: string; instructions: string };
};

export type ConnectionTest = {
  connection: Connection;
  affiliate_url: string | null;
  error: string | null;
};

export type TelegramLoginData = Record<string, string | number>;

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, { credentials: "same-origin", ...init });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(response.status, body.detail ?? response.statusText);
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export const api = {
  config: () =>
    request<{ telegram_bot_username: string; telegram_bot_id: number }>("/api/auth/config"),

  me: () => request<Me>("/api/me"),

  /** Ask the system owner to allowlist this Telegram ID (no login needed). */
  requestAccess: (telegramId: number) =>
    request<void>("/api/access-requests", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ telegram_id: telegramId }),
    }),

  logIn: (data: TelegramLoginData) =>
    request<Me>("/api/auth/telegram", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }),

  logOut: (csrfToken: string) =>
    request<void>("/api/auth/logout", {
      method: "POST",
      headers: { "X-CSRF-Token": csrfToken },
    }),

  channels: () => request<Channel[]>("/api/channels"),

  /** `channel` is an @username or chat ID, as the operator typed it. */
  registerChannel: (csrfToken: string, channel: string) =>
    request<Channel>("/api/channels", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
      body: JSON.stringify({ channel }),
    }),

  reverifyChannel: (csrfToken: string, id: string) =>
    request<Channel>(`/api/channels/${encodeURIComponent(id)}/verify`, {
      method: "POST",
      headers: { "X-CSRF-Token": csrfToken },
    }),

  removeChannel: (csrfToken: string, id: string) =>
    request<void>(`/api/channels/${encodeURIComponent(id)}`, {
      method: "DELETE",
      headers: { "X-CSRF-Token": csrfToken },
    }),

  connection: (merchant: string) =>
    request<Connection>(`/api/connections/${encodeURIComponent(merchant)}`),

  /** `cookies`: the Cookie-Editor JSON export, as pasted. */
  saveConnection: (csrfToken: string, merchant: string, cookies: string) =>
    request<Connection>(`/api/connections/${encodeURIComponent(merchant)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
      body: JSON.stringify({ cookies }),
    }),

  testConnection: (csrfToken: string, merchant: string) =>
    request<ConnectionTest>(`/api/connections/${encodeURIComponent(merchant)}/test`, {
      method: "POST",
      headers: { "X-CSRF-Token": csrfToken },
    }),

  disconnect: (csrfToken: string, merchant: string) =>
    request<void>(`/api/connections/${encodeURIComponent(merchant)}`, {
      method: "DELETE",
      headers: { "X-CSRF-Token": csrfToken },
    }),
};
