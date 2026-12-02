import { type FormEvent, useCallback, useEffect, useState } from "react";
import { ApiError, api, type Channel, type ChannelStatus } from "./api";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  ConfirmButton,
  Icon,
  Input,
  LoadingRow,
  type Tone,
  formatDate,
} from "./ui";

const STATUS_BADGE: Record<ChannelStatus, { label: string; tone: Tone }> = {
  ok: { label: "OK", tone: "success" },
  bot_not_admin: { label: "Bot not admin", tone: "warning" },
  unreachable: { label: "Unreachable", tone: "danger" },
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
  const [busy, setBusy] = useState<string | null>(null); // "register", or "verify:"/"remove:" + a channel id
  const [loadFailed, setLoadFailed] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api
      .channels()
      .then(setChannels)
      .catch((e) => {
        setLoadFailed(true);
        setError(errorMessage(e));
      });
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
    runAction(`verify:${channel.id}`, async () => {
      const updated = await api.reverifyChannel(csrfToken, channel.id);
      setChannels((current) => current?.map((c) => (c.id === updated.id ? updated : c)) ?? null);
    });

  const remove = (channel: Channel) =>
    runAction(`remove:${channel.id}`, async () => {
      await api.removeChannel(csrfToken, channel.id);
      setChannels((current) => current?.filter((c) => c.id !== channel.id) ?? null);
    });

  return (
    <Card>
      <CardHeader
        icon={<Icon.Send className="size-5" />}
        title="Destination channels"
        description={
          <>
            Where the bot publishes. Add the bot to your channel as an admin with{" "}
            <span className="font-medium text-fg-soft">Post messages</span>, then add it by its @username
            or chat ID.
          </>
        }
        aside={
          channels && channels.length > 0 ? (
            <span className="rounded-full bg-surface-muted px-2.5 py-0.5 text-xs font-medium text-fg-muted ring-1 ring-line">
              {channels.length} {channels.length === 1 ? "channel" : "channels"}
            </span>
          ) : undefined
        }
      />

      <div className="space-y-3 px-5 py-4">
        <form onSubmit={register} className="flex flex-col gap-2 sm:flex-row">
          <label htmlFor="channel-input" className="sr-only">
            Channel @username or chat ID
          </label>
          <Input
            id="channel-input"
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            placeholder="@yourchannel or -100…"
            autoComplete="off"
            className="min-w-0 sm:flex-1"
          />
          <Button
            type="submit"
            icon={<Icon.Plus />}
            loading={busy === "register"}
            disabled={busy !== null || !typed.trim()}
          >
            {busy === "register" ? "Checking…" : "Add channel"}
          </Button>
        </form>

        {error && <Alert tone="error">{error}</Alert>}
      </div>

      {channels === null ? (
        !loadFailed && <LoadingRow label="Loading channels…" />
      ) : channels.length === 0 ? (
        <div className="flex flex-col items-center border-t border-line px-5 py-8 text-center">
          <div className="flex size-11 items-center justify-center rounded-full bg-surface-muted text-fg-muted ring-1 ring-line">
            <Icon.Megaphone className="size-6" />
          </div>
          <p className="mt-3 text-sm font-medium text-fg">No channels yet</p>
          <p className="mt-1 max-w-xs text-sm text-fg-muted">
            Add your first Telegram channel above to start publishing.
          </p>
        </div>
      ) : (
        <ul className="divide-y divide-line border-t border-line">
          {channels.map((channel) => (
            <li
              key={channel.id}
              className="flex flex-wrap items-center gap-x-3.5 gap-y-2 px-5 py-3 transition-colors hover:bg-surface-muted/60"
            >
              <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-sky-50 text-sky-600 ring-1 ring-sky-100 dark:bg-sky-500/10 dark:text-sky-400 dark:ring-sky-500/20">
                <Icon.Send className="size-4" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="truncate text-sm font-medium text-fg">
                    {channel.title || channelName(channel)}
                  </p>
                  <Badge tone={STATUS_BADGE[channel.status].tone}>{STATUS_BADGE[channel.status].label}</Badge>
                </div>
                <p className="mt-0.5 flex items-center gap-1.5 truncate text-xs text-fg-muted">
                  <span className="font-mono">{channelName(channel)}</span>
                  <span aria-hidden="true">·</span>
                  <Icon.Clock className="size-3" />
                  Checked {formatDate(channel.last_checked_at)}
                </p>
              </div>
              <div className="flex items-center gap-1.5">
                <Button
                  variant="secondary"
                  size="sm"
                  icon={<Icon.Refresh className="size-3.5" />}
                  onClick={() => reverify(channel)}
                  loading={busy === `verify:${channel.id}`}
                  disabled={busy !== null}
                >
                  Re-verify
                </Button>
                <ConfirmButton
                  size="sm"
                  label="Remove"
                  question="Remove this channel?"
                  confirmLabel="Remove"
                  icon={<Icon.Trash className="size-3.5" />}
                  onConfirm={() => remove(channel)}
                  loading={busy === `remove:${channel.id}`}
                  disabled={busy !== null}
                />
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
