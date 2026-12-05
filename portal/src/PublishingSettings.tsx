import { type FormEvent, useEffect, useState } from "react";
import { ApiError, api, type ApprovalMode, type PublishingSettings as Settings } from "./api";
import { Alert, Button, Card, CardHeader, Icon, Input, LoadingRow } from "./ui";

function errorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 422) {
    return "Enter a catch-up window of 1–1440 minutes, a limit of 1–10000 (or leave it empty), and a duplicate window of 1–168 hours (or leave it empty).";
  }
  return "Something went wrong. Please try again.";
}

/** How drafts are approved, and how far back the listener catches up after downtime. */
export function PublishingSettings({ csrfToken }: { csrfToken: string }) {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [mode, setMode] = useState<ApprovalMode>("manual");
  const [minutes, setMinutes] = useState("30");
  const [limit, setLimit] = useState("200");
  const [duplicateHours, setDuplicateHours] = useState("24");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const show = (loaded: Settings) => {
    setSettings(loaded);
    setMode(loaded.manual_forward_approval_mode);
    setMinutes(String(loaded.catch_up_minutes));
    setLimit(loaded.auto_publish_limit === null ? "" : String(loaded.auto_publish_limit));
    setDuplicateHours(
      loaded.duplicate_window_hours === null ? "" : String(loaded.duplicate_window_hours),
    );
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
          auto_publish_limit: limit.trim() === "" ? null : Number(limit),
          duplicate_window_hours: duplicateHours.trim() === "" ? null : Number(duplicateHours),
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
        description="A clean draft in auto mode (no failed links, text within Telegram's length limit, not a duplicate) publishes at once; anything else waits for your review."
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
              <option value="manual">Manual</option>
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
          <label className="block">
            <span className="text-sm font-medium text-fg">Auto-publish limit (per hour)</span>
            <Input
              type="number"
              min={1}
              max={10000}
              value={limit}
              placeholder="No limit"
              onChange={(e) => setLimit(e.target.value)}
              className="mt-1 max-w-32"
            />
            <span className="mt-1 block text-xs text-fg-muted">
              Drafts over it wait for your review, so a runaway channel can't flood yours. Leave
              empty for no limit.
            </span>
          </label>
          <label className="block">
            <span className="text-sm font-medium text-fg">Duplicate window (hours)</span>
            <Input
              type="number"
              min={1}
              max={168}
              value={duplicateHours}
              placeholder="Off"
              onChange={(e) => setDuplicateHours(e.target.value)}
              className="mt-1 max-w-32"
            />
            <span className="mt-1 block text-xs text-fg-muted">
              A post from a listened channel with the same products as one that arrived within
              this many hours waits for your decision, with a note saying which. Posts you forward
              by hand are never held. Leave empty to switch this off.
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
