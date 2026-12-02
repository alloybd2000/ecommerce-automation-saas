import { type FormEvent, useState } from "react";
import { ApiError, api } from "./api";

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
      <section className="rounded-lg bg-emerald-50 p-4 text-sm text-emerald-800">
        Request sent. Once the owner approves it, log in below with Telegram.
      </section>
    );
  }

  return (
    <section className="space-y-3 rounded-lg bg-slate-50 p-4 ring-1 ring-slate-200">
      <h2 className="font-medium">New here? Request access</h2>
      <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-600">
        <li>
          In Telegram, open{" "}
          <a
            href="https://t.me/userinfobot"
            target="_blank"
            rel="noreferrer"
            className="font-medium text-sky-700 underline"
          >
            @userinfobot
          </a>{" "}
          and press <span className="font-medium">Start</span>.
        </li>
        <li>
          It replies with your account details. Copy the number after{" "}
          <span className="font-medium">Id</span> (not your @username).
        </li>
        <li>Paste it below and send. The owner gets your request on Telegram.</li>
      </ol>
      <form onSubmit={submit} className="space-y-2">
        <label htmlFor="telegram-id" className="sr-only">
          Telegram ID
        </label>
        <div className="flex gap-2">
          <input
            id="telegram-id"
            inputMode="numeric"
            autoComplete="off"
            placeholder="e.g. 123456789"
            value={telegramId}
            onChange={(e) => setTelegramId(e.target.value)}
            className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={busy}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
          >
            {busy ? "Sending…" : "Request access"}
          </button>
        </div>
        {error && (
          <p role="alert" className="text-sm text-red-700">
            {error}
          </p>
        )}
      </form>
    </section>
  );
}
