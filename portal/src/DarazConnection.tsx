import { type FormEvent, useCallback, useEffect, useState } from "react";
import { ApiError, api, type Connection, type ConnectionStatus } from "./api";

const MERCHANT = "daraz";

const STATUS_BADGE: Record<ConnectionStatus, { label: string; className: string }> = {
  active: { label: "Active", className: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  expired: { label: "Expired", className: "bg-amber-50 text-amber-800 ring-amber-200" },
  not_connected: { label: "Not connected", className: "bg-slate-50 text-slate-600 ring-slate-200" },
};

function errorMessage(error: unknown): string {
  // The API's refusals (409, 422, 503) carry a reason written for the operator.
  if (error instanceof ApiError && [409, 422, 503].includes(error.status)) {
    return error.message;
  }
  return "Something went wrong. Please try again.";
}

function when(at: string | null): string {
  return at ? new Date(at).toLocaleString() : "never";
}

/** Paste the Daraz affiliate dashboard cookies, see the status, test, disconnect and wipe.
 * The cookies are sent once and never shown again: the API doesn't return them. */
export function DarazConnection({ csrfToken }: { csrfToken: string }) {
  const [connection, setConnection] = useState<Connection | null>(null);
  const [pasted, setPasted] = useState("");
  const [busy, setBusy] = useState<"save" | "test" | "disconnect" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tested, setTested] = useState<{ url: string | null; error: string | null } | null>(null);

  const load = useCallback(() => {
    api
      .connection(MERCHANT)
      .then(setConnection)
      .catch((e) => setError(errorMessage(e)));
  }, []);

  useEffect(load, [load]);

  const run = async (key: "save" | "test" | "disconnect", action: () => Promise<void>) => {
    setBusy(key);
    setError(null);
    setTested(null);
    try {
      await action();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(null);
    }
  };

  const save = (event: FormEvent) => {
    event.preventDefault();
    if (!pasted.trim()) return;
    run("save", async () => {
      setConnection(await api.saveConnection(csrfToken, MERCHANT, pasted));
      setPasted("");
    });
  };

  const test = () =>
    run("test", async () => {
      const result = await api.testConnection(csrfToken, MERCHANT);
      setConnection(result.connection);
      setTested({ url: result.affiliate_url, error: result.error });
    });

  const disconnect = () =>
    run("disconnect", async () => {
      await api.disconnect(csrfToken, MERCHANT);
      load();
    });

  const connected = connection !== null && connection.status !== "not_connected";

  return (
    <section className="space-y-4">
      <div className="flex items-center gap-3">
        <h2 className="text-lg font-semibold">Daraz connection</h2>
        {connection && (
          <span
            className={`rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${STATUS_BADGE[connection.status].className}`}
          >
            {STATUS_BADGE[connection.status].label}
          </span>
        )}
      </div>

      {connection === null ? (
        <p className="text-sm text-slate-500">Loading…</p>
      ) : (
        <>
          <p className="text-sm text-slate-600">{connection.credential_form.instructions}</p>

          {connected && (
            <div className="space-y-1 text-sm text-slate-600">
              <p>
                Cookies saved {when(connection.connected_at)} · last verified{" "}
                {when(connection.last_verified_at)} · last checked{" "}
                {when(connection.last_checked_at)}
              </p>
              {connection.expired_at && (
                <p className="text-amber-800">Found expired {when(connection.expired_at)}</p>
              )}
              {connection.last_error && (
                <p className="text-amber-800">Last error: {connection.last_error}</p>
              )}
            </div>
          )}

          <form onSubmit={save} className="space-y-2">
            <textarea
              value={pasted}
              onChange={(e) => setPasted(e.target.value)}
              placeholder='[{"domain": ".daraz.com.bd", "name": "…", "value": "…", …}]'
              aria-label={connection.credential_form.label}
              rows={4}
              spellCheck={false}
              autoComplete="off"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs"
            />
            <div className="flex flex-wrap gap-2">
              <button
                type="submit"
                disabled={busy !== null || !pasted.trim()}
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
              >
                {busy === "save" ? "Saving…" : connected ? "Replace cookies" : "Save cookies"}
              </button>
              {connected && (
                <>
                  <button
                    type="button"
                    onClick={test}
                    disabled={busy !== null}
                    className="rounded-lg px-4 py-2 text-sm ring-1 ring-slate-300 hover:bg-slate-50 disabled:opacity-50"
                  >
                    {busy === "test" ? "Testing…" : "Test connection"}
                  </button>
                  <button
                    type="button"
                    onClick={disconnect}
                    disabled={busy !== null}
                    className="rounded-lg px-4 py-2 text-sm text-red-700 ring-1 ring-red-200 hover:bg-red-50 disabled:opacity-50"
                  >
                    Disconnect &amp; wipe
                  </button>
                </>
              )}
            </div>
          </form>
        </>
      )}

      {tested?.url && (
        <p role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">
          It works. Daraz made this affiliate link:{" "}
          <a href={tested.url} target="_blank" rel="noreferrer" className="break-all underline">
            {tested.url}
          </a>
        </p>
      )}
      {tested?.error && (
        <p role="alert" className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
          {tested.error}
        </p>
      )}
      {error && (
        <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
          {error}
        </p>
      )}
    </section>
  );
}
