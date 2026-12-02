import { type FormEvent, useState } from "react";
import { ApiError, api } from "./api";
import { Alert, Button, Icon, Input, StepNumber } from "./ui";

function errorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 429) {
    return "Too many access requests right now. Please try again later.";
  }
  if (error instanceof ApiError && error.status === 422) {
    return "That doesn't look like a Telegram ID. It's a number, like 123456789.";
  }
  return "Something went wrong. Please try again.";
}

/** For someone not allowlisted yet: they type their numeric Telegram ID, and the bot
 * tells the system owner, who decides whether to let them in. */
export function RequestAccess() {
  const [telegramId, setTelegramId] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const id = telegramId.trim();
    if (!/^\d+$/.test(id)) {
      setError("Enter your Telegram ID: digits only, like 123456789.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.requestAccess(Number(id));
      setSent(true);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  if (sent) {
    return (
      <Alert tone="success" title="Request sent">
        Once the owner approves it, log in with Telegram.
      </Alert>
    );
  }

  return (
    <section className="space-y-4 rounded-xl bg-surface p-5 shadow-xs ring-1 ring-line dark:shadow-none">
      <div>
        <h2 className="text-sm font-semibold text-fg">New here? Request access</h2>
        <p className="mt-0.5 text-sm text-fg-muted">The system owner approves new accounts.</p>
      </div>
      <ol className="space-y-2.5 text-sm text-fg-soft">
        {[
          <>
            In Telegram, open{" "}
            <a
              href="https://t.me/userinfobot"
              target="_blank"
              rel="noreferrer"
              className="font-medium text-brand-600 underline-offset-2 hover:underline dark:text-brand-300"
            >
              @userinfobot
            </a>{" "}
            and press <span className="font-medium text-fg">Start</span>.
          </>,
          <>
            It replies with your account details. Copy the number after{" "}
            <span className="font-medium text-fg">Id</span> (not your @username).
          </>,
          <>Paste it below and send. The owner gets your request on Telegram.</>,
        ].map((step, i) => (
          <li key={i} className="flex gap-3">
            <StepNumber n={i + 1} muted />
            <span className="leading-relaxed">{step}</span>
          </li>
        ))}
      </ol>
      <form onSubmit={submit} className="space-y-2">
        <label htmlFor="telegram-id" className="sr-only">
          Telegram ID
        </label>
        <div className="flex flex-col gap-2 sm:flex-row">
          <Input
            id="telegram-id"
            inputMode="numeric"
            autoComplete="off"
            placeholder="e.g. 123456789"
            value={telegramId}
            onChange={(e) => setTelegramId(e.target.value)}
            aria-invalid={error ? true : undefined}
            className="min-w-0 font-mono sm:flex-1"
          />
          <Button type="submit" variant="secondary" icon={<Icon.Send />} loading={busy}>
            {busy ? "Sending…" : "Request access"}
          </Button>
        </div>
        {error && <Alert tone="error">{error}</Alert>}
      </form>
    </section>
  );
}
