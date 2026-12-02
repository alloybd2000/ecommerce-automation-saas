import { useCallback, useEffect, useState } from "react";
import { ApiError, api, type Me, type TelegramLoginData } from "./api";
import { Channels } from "./Channels";
import { DarazConnection } from "./DarazConnection";
import { RequestAccess } from "./RequestAccess";
import { TelegramLoginButton } from "./TelegramLoginButton";

type State =
  | { kind: "loading" }
  | { kind: "logged-out"; botUsername: string; error?: string }
  | { kind: "logged-in"; me: Me; error?: string };

function loginError(error: unknown): string {
  if (error instanceof ApiError && error.status === 403) {
    return "This Telegram account isn't allowed to use the portal yet. Request access above, then log in again once the owner approves it.";
  }
  if (error instanceof ApiError && error.status === 401) {
    return "The Telegram login couldn't be verified. Please try again.";
  }
  return "Something went wrong. Please try again.";
}

export function App() {
  const [state, setState] = useState<State>({ kind: "loading" });

  const showLogin = useCallback(async (error?: string) => {
    const { telegram_bot_username } = await api.config();
    setState({ kind: "logged-out", botUsername: telegram_bot_username, error });
  }, []);

  useEffect(() => {
    api
      .me()
      .then((me) => setState({ kind: "logged-in", me }))
      .catch(() => showLogin());
  }, [showLogin]);

  const onAuth = useCallback(
    (data: TelegramLoginData) => {
      api
        .logIn(data)
        .then((me) => setState({ kind: "logged-in", me }))
        .catch((error) => showLogin(loginError(error)));
    },
    [showLogin],
  );

  const logOut = async (me: Me) => {
    try {
      await api.logOut(me.csrf_token);
    } catch {
      // Still logged in: say so rather than pretending the logout worked.
      setState({ kind: "logged-in", me, error: "Logging out failed. Please try again." });
      return;
    }
    await showLogin();
  };

  return (
    <main className="min-h-screen bg-slate-50 text-slate-900 flex items-center justify-center p-4">
      <div
        className={`w-full ${state.kind === "logged-in" ? "max-w-2xl" : "max-w-sm"} rounded-2xl bg-white p-8 shadow-sm ring-1 ring-slate-200`}
      >
        <h1 className="text-xl font-semibold">Affiliate Portal</h1>

        {state.kind === "loading" && <p className="mt-4 text-slate-500">Loading…</p>}

        {state.kind === "logged-out" && (
          <div className="mt-6 space-y-4">
            <RequestAccess />
            <p className="text-slate-600">Already approved? Log in with the Telegram account you use with the bot.</p>
            {state.error && (
              <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
                {state.error}
              </p>
            )}
            {state.botUsername ? (
              <TelegramLoginButton botUsername={state.botUsername} onAuth={onAuth} />
            ) : (
              <p className="text-sm text-red-700">The portal is missing its bot configuration.</p>
            )}
          </div>
        )}

        {state.kind === "logged-in" && (
          <div className="mt-6 space-y-4">
            <p>
              Logged in as <span className="font-medium">{state.me.display_name}</span>
            </p>
            {state.error && (
              <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
                {state.error}
              </p>
            )}
            <button
              type="button"
              onClick={() => logOut(state.me)}
              className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700"
            >
              Log out
            </button>
            <hr className="border-slate-200" />
            <DarazConnection csrfToken={state.me.csrf_token} />
            <hr className="border-slate-200" />
            <Channels csrfToken={state.me.csrf_token} />
          </div>
        )}
      </div>
    </main>
  );
}
