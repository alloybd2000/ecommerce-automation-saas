import { type FormEvent, useCallback, useEffect, useState } from "react";
import { ApiError, api, type ConnectionStatus, type Listener } from "./api";
import { ListenedChannels } from "./ListenedChannels";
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

const STATUS_BADGE: Record<ConnectionStatus, { label: string; tone: Tone }> = {
  active: { label: "Active", tone: "success" },
  expired: { label: "Expired", tone: "warning" },
  not_connected: { label: "Not connected", tone: "neutral" },
};

type Busy = "step" | "cancel" | "disconnect" | null;

function errorMessage(error: unknown): string {
  // The API's refusals carry a reason written for the operator.
  if (error instanceof ApiError && [409, 422, 502, 503].includes(error.status)) {
    return error.message;
  }
  return "Something went wrong. Please try again.";
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs font-medium text-fg-muted">{label}</dt>
      <dd className="mt-0.5 truncate text-sm font-medium text-fg">{value}</dd>
    </div>
  );
}

/** Connect the operator's own Telegram account (phone → code → 2FA password), see its
 * status, and disconnect it, which logs the session out of Telegram and wipes it. */
export function ListenerConnection({ csrfToken }: { csrfToken: string }) {
  const [listener, setListener] = useState<Listener | null>(null);
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState<Busy>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api
      .listener()
      .then(setListener)
      .catch((e) => setError(errorMessage(e)));
  }, []);

  useEffect(load, [load]);

  const run = async (key: Busy, action: () => Promise<void>) => {
    setBusy(key);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(errorMessage(e));
      // A refused step may have ended the login (an expired code): show where it stands.
      load();
    } finally {
      setBusy(null);
    }
  };

  const step = listener?.login?.step ?? "phone";

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!value.trim()) return;
    run("step", async () => {
      const next =
        step === "phone"
          ? await api.listenerStep(csrfToken, "login", { phone: value })
          : step === "code"
            ? await api.listenerStep(csrfToken, "login/code", { code: value })
            : await api.listenerStep(csrfToken, "login/password", { password: value });
      setListener(next);
      setValue("");
    });
  };

  const cancel = () =>
    run("cancel", async () => {
      await api.cancelListenerLogin(csrfToken);
      setValue("");
      load();
    });

  const disconnect = () =>
    run("disconnect", async () => {
      await api.disconnectListener(csrfToken);
      load();
    });

  const connected = listener !== null && listener.status !== "not_connected";
  const badge = listener && STATUS_BADGE[listener.status];

  return (
    <Card>
      <CardHeader
        icon={<Icon.Telegram className="size-5" />}
        title="Listener"
        description="The Telegram account that reads your listened channels and forwards their deal posts to the bot."
        aside={badge && <Badge tone={badge.tone}>{badge.label}</Badge>}
      />

      {listener === null ? (
        error ? (
          <div className="px-5 py-4">
            <Alert tone="error">{error}</Alert>
          </div>
        ) : (
          <LoadingRow label="Loading listener…" />
        )
      ) : (
        <div className="space-y-4 px-5 py-4">
          {connected && listener.account && (
            <dl className="grid grid-cols-1 gap-3 rounded-lg bg-surface-muted px-4 py-3 ring-1 ring-inset ring-line sm:grid-cols-3">
              <Fact
                label="Account"
                value={
                  listener.account.username
                    ? `${listener.account.name} (@${listener.account.username})`
                    : listener.account.name
                }
              />
              <Fact label="Connected" value={formatDate(listener.connected_at)} />
              <Fact label="Last post received" value={formatDate(listener.last_post_at)} />
            </dl>
          )}

          {listener.expired_at && (
            <Alert tone="warning" title={`Stopped working ${formatDate(listener.expired_at)}`}>
              {listener.last_error && <p>{listener.last_error}</p>}
              <p>Log in again below to reconnect.</p>
            </Alert>
          )}

          {!connected && step === "phone" && (
            <Alert tone="warning" title="Use a spare Telegram account if you can">
              The system acts as this account around the clock. Telegram may limit or ban
              accounts that behave like bots, so a spare number keeps your personal account
              safe. Nothing is forwarded until you switch listening on for a channel.
            </Alert>
          )}

          {(!connected || listener.status === "expired" || listener.login) && (
            <form onSubmit={submit} className="space-y-3">
              <div>
                <label htmlFor="listener-input" className="text-sm font-medium text-fg">
                  {step === "phone"
                    ? connected
                      ? "Reconnect: phone number"
                      : "Phone number"
                    : step === "code"
                      ? "Login code"
                      : "2FA password"}
                </label>
                <p className="mt-0.5 text-sm text-fg-muted">
                  {step === "phone"
                    ? "The Telegram account's number, in international format. Telegram sends it a login code."
                    : step === "code"
                      ? `Enter the code Telegram sent to ${listener.login?.phone} (in the Telegram app, from "Telegram").`
                      : "This account has two-step verification. Enter its password."}
                </p>
              </div>
              <Input
                id="listener-input"
                type={step === "password" ? "password" : "text"}
                inputMode={step === "code" ? "numeric" : step === "phone" ? "tel" : undefined}
                autoComplete={step === "password" ? "current-password" : step === "code" ? "one-time-code" : "tel"}
                placeholder={step === "phone" ? "+8801XXXXXXXXX" : step === "code" ? "12345" : ""}
                value={value}
                onChange={(e) => setValue(e.target.value)}
              />
              <p className="flex items-center gap-1.5 text-xs text-fg-muted">
                <Icon.Shield className="size-3.5" />
                The session is stored encrypted and is never shown again.
              </p>
              <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3">
                <Button type="submit" icon={<Icon.Send />} loading={busy === "step"} disabled={busy !== null || !value.trim()}>
                  {step === "phone" ? "Send code" : step === "code" ? "Verify code" : "Log in"}
                </Button>
                {listener.login && (
                  <Button variant="ghost" onClick={cancel} loading={busy === "cancel"} disabled={busy !== null}>
                    Cancel
                  </Button>
                )}
              </div>
            </form>
          )}

          {connected && (
            <div className="flex justify-end">
              <ConfirmButton
                label="Disconnect & wipe"
                question="Log this account out and wipe its session?"
                confirmLabel="Disconnect & wipe"
                icon={<Icon.Trash />}
                onConfirm={disconnect}
                loading={busy === "disconnect"}
                disabled={busy !== null}
              />
            </div>
          )}

          {error && <Alert tone="error">{error}</Alert>}
        </div>
      )}
      {listener?.status === "active" && <ListenedChannels csrfToken={csrfToken} onListenerChanged={load} />}
    </Card>
  );
}
