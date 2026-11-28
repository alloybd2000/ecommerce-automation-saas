import { type FormEvent, useCallback, useEffect, useState } from "react";
import { ApiError, api, type Channel, type ChannelStatus } from "./api";

const STATUS_BADGE: Record<ChannelStatus, { label: string; className: string }> = {
  ok: { label: "OK", className: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  bot_not_admin: { label: "Bot not admin", className: "bg-amber-50 text-amber-800 ring-amber-200" },
  unreachable: { label: "Unreachable", className: "bg-red-50 text-red-700 ring-red-200" },
};

function errorMessage(error: unknown): string {
  // The API's refusals (422, 409, 502) carry a reason written for the operator.
  if (error instanceof ApiError && [409, 422, 502].includes(error.status)) {
    return error.message;
  }
  return "Something went wrong. Please try again.";
}

function channelName(channel: Channel): string {
  return channel.username ? `@${channel.username}` : String(channel.chat_id);
}

/** Register, list, re-verify and remove the operator's destination channels. */
export function Channels({ csrfToken }: { csrfToken: string }) {
  const [channels, setChannels] = useState<Channel[] | null>(null);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState<string | null>(null); // "register" or a channel id
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api
      .channels()
      .then(setChannels)
      .catch((e) => setError(errorMessage(e)));
  }, []);

  useEffect(load, [load]);

  const runAction = async (key: string, action: () => Promise<void>) => {
    setBusy(key);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(null);
    }
  };

  const register = (event: FormEvent) => {
    event.preventDefault();
    if (!typed.trim()) return;
    runAction("register", async () => {
      const channel = await api.registerChannel(csrfToken, typed);
      setChannels((current) => [...(current ?? []), channel]);
      setTyped("");
    });
  };

  const reverify = (channel: Channel) =>
    runAction(channel.id, async () => {
      const updated = await api.reverifyChannel(csrfToken, channel.id);
      setChannels((current) => current?.map((c) => (c.id === updated.id ? updated : c)) ?? null);
    });

  const remove = (channel: Channel) =>
    runAction(channel.id, async () => {
      await api.removeChannel(csrfToken, channel.id);
      setChannels((current) => current?.filter((c) => c.id !== channel.id) ?? null);
    });

  return (
    <section className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold">Destination channels</h2>
        <p className="text-sm text-slate-600">
          Where the bot publishes. Add the bot to your channel as an admin with “Post messages”,
          then register the channel by its @username or chat ID.
        </p>
      </div>

      <form onSubmit={register} className="flex gap-2">
        <input
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          placeholder="@channel or -100…"
          aria-label="Channel @username or chat ID"
          className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <button
          type="submit"
          disabled={busy !== null || !typed.trim()}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
        >
          {busy === "register" ? "Checking…" : "Register"}
        </button>
      </form>

      {error && (
        <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
          {error}
        </p>
      )}

      {channels === null ? (
        <p className="text-sm text-slate-500">Loading channels…</p>
      ) : channels.length === 0 ? (
        <p className="text-sm text-slate-500">No channels registered yet.</p>
      ) : (
        <ul className="divide-y divide-slate-200 rounded-lg ring-1 ring-slate-200">
          {channels.map((channel) => (
            <li key={channel.id} className="flex flex-wrap items-center gap-3 p-3">
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{channel.title || channelName(channel)}</p>
                <p className="truncate text-xs text-slate-500">
                  {channelName(channel)} · checked{" "}
                  {new Date(channel.last_checked_at).toLocaleString()}
                </p>
              </div>
              <span
                className={`rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${STATUS_BADGE[channel.status].className}`}
              >
                {STATUS_BADGE[channel.status].label}
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => reverify(channel)}
                  disabled={busy !== null}
                  className="rounded-lg px-3 py-1 text-sm ring-1 ring-slate-300 hover:bg-slate-50 disabled:opacity-50"
                >
                  {busy === channel.id ? "…" : "Re-verify"}
                </button>
                <button
                  type="button"
                  onClick={() => remove(channel)}
                  disabled={busy !== null}
                  className="rounded-lg px-3 py-1 text-sm text-red-700 ring-1 ring-red-200 hover:bg-red-50 disabled:opacity-50"
                >
                  Remove
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
