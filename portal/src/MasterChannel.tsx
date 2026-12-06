import { type FormEvent, useEffect, useState } from "react";
import { ApiError, api, type MasterChannel as Master, type MasterChannelStatus } from "./api";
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

const STATUS_BADGE: Record<MasterChannelStatus, { label: string; tone: Tone }> = {
  ok: { label: "OK", tone: "success" },
  bot_not_admin: { label: "Bot not admin", tone: "warning" },
  unreachable: { label: "Unreachable", tone: "danger" },
  public: { label: "Public", tone: "danger" },
};

function errorMessage(error: unknown): string {
  // The API's refusals (422, 502) carry a reason written for the operator.
  if (error instanceof ApiError && [422, 502].includes(error.status)) {
    return error.message;
  }
  return "Something went wrong. Please try again.";
}

function channelName(master: Master): string {
  return master.username ? `@${master.username}` : String(master.chat_id);
}

/** The operator's master channel: set it, see whether the bot can post there, replace or
 * remove it. */
export function MasterChannel({ csrfToken }: { csrfToken: string }) {
  // undefined: not loaded yet; null: none set.
  const [master, setMaster] = useState<Master | null | undefined>(undefined);
  const [held, setHeld] = useState(0);
  const [typed, setTyped] = useState("");
  const [replacing, setReplacing] = useState(false);
  const [busy, setBusy] = useState<"set" | "verify" | "remove" | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .masterChannel()
      .then(({ master_channel, held_drafts }) => {
        setMaster(master_channel);
        setHeld(held_drafts);
      })
      .catch((e) => {
        setLoadFailed(true);
        setError(errorMessage(e));
      });
  }, []);

  const runAction = async (key: "set" | "verify" | "remove", action: () => Promise<void>) => {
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

  const set = (event: FormEvent) => {
    event.preventDefault();
    if (!typed.trim()) return;
    runAction("set", async () => {
      const view = await api.setMasterChannel(csrfToken, typed);
      setMaster(view.master_channel);
      setHeld(view.held_drafts);
      setTyped("");
      setReplacing(false);
    });
  };

  const reverify = () =>
    runAction("verify", async () => {
      const view = await api.reverifyMasterChannel(csrfToken);
      setMaster(view.master_channel);
      setHeld(view.held_drafts);
    });

  const remove = () =>
    runAction("remove", async () => {
      await api.removeMasterChannel(csrfToken);
      setMaster(null);
      setReplacing(false);
    });

  const showForm = master === null || replacing;

  return (
    <Card>
      <CardHeader
        icon={<Icon.Shield className="size-5" />}
        title="Master channel"
        description={
          <>
            Your own private channel where the bot posts every draft, and where you review it before
            it goes to your destination channels. Without it, drafts wait and nothing is published. Create a private channel, add the bot as an admin
            with <span className="font-medium text-fg-soft">Post messages</span>, then set it here by
            its chat ID. It can't be public, and it can't be one of your destination channels.
          </>
        }
      />

      {held > 0 && (
        <div className="border-t border-line px-5 py-3">
          <Alert tone="warning">
            {held} {held === 1 ? "draft is" : "drafts are"} waiting.{" "}
            {!master
              ? "Set your master channel and they will be posted there."
              : master.status === "public"
                ? "Your master channel is public, so anyone could read them: set its type to Private in Telegram, then re-verify."
                : "The bot can't post in your master channel: make it an admin there with Post messages, then re-verify."}{" "}
            Drafts older than your catch-up window are skipped.
          </Alert>
        </div>
      )}

      {master === undefined ? (
        !loadFailed && <LoadingRow label="Loading master channel…" />
      ) : (
        master !== null && (
          <div className="flex flex-wrap items-center gap-x-3.5 gap-y-2 border-t border-line px-5 py-3">
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <p className="truncate text-sm font-medium text-fg">
                  {master.title || channelName(master)}
                </p>
                <Badge tone={STATUS_BADGE[master.status].tone}>{STATUS_BADGE[master.status].label}</Badge>
              </div>
              <p className="mt-0.5 flex items-center gap-1.5 truncate text-xs text-fg-muted">
                <span className="font-mono">{channelName(master)}</span>
                <span aria-hidden="true">·</span>
                <Icon.Clock className="size-3" />
                Checked {formatDate(master.last_checked_at)}
              </p>
            </div>
            <div className="flex items-center gap-1.5">
              <Button
                variant="secondary"
                size="sm"
                icon={<Icon.Refresh className="size-3.5" />}
                onClick={reverify}
                loading={busy === "verify"}
                disabled={busy !== null}
              >
                Re-verify
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setReplacing((on) => !on)}
                disabled={busy !== null}
              >
                {replacing ? "Cancel" : "Replace"}
              </Button>
              <ConfirmButton
                size="sm"
                label="Remove"
                question="Remove your master channel?"
                confirmLabel="Remove"
                icon={<Icon.Trash className="size-3.5" />}
                onConfirm={remove}
                loading={busy === "remove"}
                disabled={busy !== null}
              />
            </div>
          </div>
        )
      )}

      {(showForm || error) && (
        <div className="space-y-3 border-t border-line px-5 py-4">
          {showForm && (
            <form onSubmit={set} className="flex flex-col gap-2 sm:flex-row">
              <label htmlFor="master-channel-input" className="sr-only">
                Master channel chat ID
              </label>
              <Input
                id="master-channel-input"
                value={typed}
                onChange={(e) => setTyped(e.target.value)}
                placeholder="-1001234567890"
                autoComplete="off"
                className="min-w-0 sm:flex-1"
              />
              <Button
                type="submit"
                icon={<Icon.Plus />}
                loading={busy === "set"}
                disabled={busy !== null || !typed.trim()}
              >
                {busy === "set" ? "Checking…" : master ? "Replace master channel" : "Set master channel"}
              </Button>
            </form>
          )}
          {error && <Alert tone="error">{error}</Alert>}
        </div>
      )}
    </Card>
  );
}
