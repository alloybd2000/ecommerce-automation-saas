// The portal API, on the portal's own origin (/api). The session is an HTTP-only
// cookie the browser sends automatically; state-changing calls also send the CSRF token.

/** The logged-in operator and this session's CSRF token. */
export type Me = {
  id: string;
  display_name: string;
  csrf_token: string;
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
  config: () => request<{ telegram_bot_username: string }>("/api/auth/config"),

  me: () => request<Me>("/api/me"),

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
};
