import { type FormEvent, useEffect, useState } from "react";
import { ApiError, api, type ApprovalMode, type PublishingSettings as Settings } from "./api";
import { Alert, Button, Card, CardHeader, Icon, Input, LoadingRow } from "./ui";

function errorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 422) {
    return "Enter a catch-up window between 1 and 1440 minutes.";
  }
  return "Something went wrong. Please try again.";
}

/** How drafts are approved, and how far back the listener catches up after downtime. */
export function PublishingSettings({ csrfToken }: { csrfToken: string }) {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [mode, setMode] = useState<ApprovalMode>("manual");
  const [minutes, setMinutes] = useState("30");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const show = (loaded: Settings) => {
    setSettings(loaded);
    setMode(loaded.manual_forward_approval_mode);
    setMinutes(String(loaded.catch_up_minutes));
  };

  useEffect(() => {
    api
      .publishingSettings()
      .then(show)
      .catch((e) => setError(errorMessage(e)));
  }, []);

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      show(
        await api.updatePublishingSettings(csrfToken, {
          manual_forward_approval_mode: mode,
          catch_up_minutes: Number(minutes),
        }),
      );
      setSaved(true);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <CardHeader
        icon={<Icon.Zap className="size-5" />}
        title="Publishing settings"
        description="A clean draft in auto mode (no failed links) publishes at once; anything else waits for your review."
      />
      {settings === null ? (
        error ? (
          <div className="px-5 py-4">
            <Alert tone="error">{error}</Alert>
          </div>
        ) : (
          <LoadingRow label="Loading your settings…" />
        )
      ) : (
        <form onSubmit={save} className="space-y-4 px-5 py-4">
          <label className="block">
            <span className="text-sm font-medium text-fg">Posts you forward by hand</span>
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value as ApprovalMode)}
              className="mt-1 block h-9 w-full max-w-xs rounded-lg border-0 bg-surface px-2 text-sm text-fg ring-1 ring-inset ring-line-strong"
            >
              <option value="manual">Manual review</option>
              <option value="auto_when_clean">Auto-publish when clean</option>
            </select>
            <span className="mt-1 block text-xs text-fg-muted">
              Listened channels each have their own mode, in the Listener card.
            </span>
          </label>
          <label className="block">
            <span className="text-sm font-medium text-fg">Catch-up window (minutes)</span>
            <Input
              type="number"
              min={1}
              max={1440}
              value={minutes}
              onChange={(e) => setMinutes(e.target.value)}
              className="mt-1 max-w-32"
            />
            <span className="mt-1 block text-xs text-fg-muted">
              After the listener was offline, posts older than this are skipped and counted.
            </span>
          </label>
          {error && <Alert tone="error">{error}</Alert>}
          {saved && <Alert tone="success">Saved.</Alert>}
          <Button type="submit" loading={busy}>
            Save
          </Button>
        </form>
      )}
    </Card>
  );
}
