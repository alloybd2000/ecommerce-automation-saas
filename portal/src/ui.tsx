// The portal's UI kit, so every screen shares one look. No component library: the
// portal is a handful of screens, and Tailwind classes are enough.
import { type ComponentProps, type ReactNode, useEffect, useRef, useState } from "react";

function cx(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(" ");
}

type IconProps = { className?: string };

function Svg({ className, children }: IconProps & { children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={cx("size-4 shrink-0", className)}
    >
      {children}
    </svg>
  );
}

/** Inline stroke icons (24px grid, Lucide-style), so the portal ships no icon font. */
export const Icon = {
  Logo: ({ className }: IconProps) => (
    <Svg className={className}>
      <path d="M3 17l6-6 4 4 8-8" />
      <path d="M14 7h7v7" />
    </Svg>
  ),
  Link: ({ className }: IconProps) => (
    <Svg className={className}>
      <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
      <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
    </Svg>
  ),
  Send: ({ className }: IconProps) => (
    <Svg className={className}>
      <path d="M22 2 11 13" />
      <path d="M22 2 15 22l-4-9-9-4 20-7z" />
    </Svg>
  ),
  Megaphone: ({ className }: IconProps) => (
    <Svg className={className}>
      <path d="m3 11 18-5v12L3 14v-3z" />
      <path d="M11.6 16.8a3 3 0 1 1-5.8-1.6" />
    </Svg>
  ),
  Shield: ({ className }: IconProps) => (
    <Svg className={className}>
      <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
      <path d="m9 12 2 2 4-4" />
    </Svg>
  ),
  Zap: ({ className }: IconProps) => (
    <Svg className={className}>
      <path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z" />
    </Svg>
  ),
  Refresh: ({ className }: IconProps) => (
    <Svg className={className}>
      <path d="M21 12a9 9 0 0 1-15.5 6.2L3 16" />
      <path d="M3 12a9 9 0 0 1 15.5-6.2L21 8" />
      <path d="M21 3v5h-5" />
      <path d="M3 21v-5h5" />
    </Svg>
  ),
  Trash: ({ className }: IconProps) => (
    <Svg className={className}>
      <path d="M3 6h18" />
      <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6" />
      <path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
    </Svg>
  ),
  Plus: ({ className }: IconProps) => (
    <Svg className={className}>
      <path d="M12 5v14" />
      <path d="M5 12h14" />
    </Svg>
  ),
  LogOut: ({ className }: IconProps) => (
    <Svg className={className}>
      <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
      <path d="m16 17 5-5-5-5" />
      <path d="M21 12H9" />
    </Svg>
  ),
  External: ({ className }: IconProps) => (
    <Svg className={className}>
      <path d="M15 3h6v6" />
      <path d="M10 14 21 3" />
      <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
    </Svg>
  ),
  CheckCircle: ({ className }: IconProps) => (
    <Svg className={className}>
      <path d="M22 11.1V12a10 10 0 1 1-5.9-9.1" />
      <path d="m9 11 3 3L22 4" />
    </Svg>
  ),
  AlertCircle: ({ className }: IconProps) => (
    <Svg className={className}>
      <circle cx="12" cy="12" r="10" />
      <path d="M12 8v4" />
      <path d="M12 16h.01" />
    </Svg>
  ),
  AlertTriangle: ({ className }: IconProps) => (
    <Svg className={className}>
      <path d="m21.7 18-8-14a2 2 0 0 0-3.4 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.7-3z" />
      <path d="M12 9v4" />
      <path d="M12 17h.01" />
    </Svg>
  ),
  Cookie: ({ className }: IconProps) => (
    <Svg className={className}>
      <path d="M12 2a10 10 0 1 0 10 10 4 4 0 0 1-5-5 4 4 0 0 1-5-5" />
      <path d="M8.5 8.5h.01" />
      <path d="M16 15.5h.01" />
      <path d="M12 12h.01" />
      <path d="M11 17h.01" />
      <path d="M7 14h.01" />
    </Svg>
  ),
  Sun: ({ className }: IconProps) => (
    <Svg className={className}>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" />
    </Svg>
  ),
  Moon: ({ className }: IconProps) => (
    <Svg className={className}>
      <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9z" />
    </Svg>
  ),
  Monitor: ({ className }: IconProps) => (
    <Svg className={className}>
      <rect x="2" y="3" width="20" height="14" rx="2" />
      <path d="M8 21h8M12 17v4" />
    </Svg>
  ),
  /** Telegram's mark (filled), for the login button. */
  Telegram: ({ className }: IconProps) => (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={cx("size-5 shrink-0", className)}>
      <path
        fill="currentColor"
        d="M9.78 18.65l.28-4.23 7.68-6.92c.34-.31-.07-.46-.52-.19L7.74 13.3 3.64 12c-.88-.25-.89-.86.2-1.3l15.97-6.16c.73-.33 1.43.18 1.15 1.3l-2.72 12.81c-.19.91-.74 1.13-1.5.71L12.6 16.3l-1.99 1.93c-.23.23-.42.42-.83.42z"
      />
    </svg>
  ),
  Clock: ({ className }: IconProps) => (
    <Svg className={className}>
      <circle cx="12" cy="12" r="10" />
      <path d="M12 6v6l4 2" />
    </Svg>
  ),
};

export function Spinner({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={cx("size-4 animate-spin", className)}>
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="3" fill="none" opacity="0.25" />
      <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" fill="none" strokeLinecap="round" />
    </svg>
  );
}

type Variant = "primary" | "secondary" | "danger" | "danger-ghost" | "ghost";
type Size = "sm" | "md";

const VARIANTS: Record<Variant, string> = {
  primary:
    "bg-brand-600 text-white shadow-sm hover:bg-brand-700 disabled:bg-brand-600",
  secondary:
    "bg-surface text-fg-soft shadow-xs ring-1 ring-inset ring-line-strong hover:bg-surface-muted hover:text-fg",
  danger: "bg-red-600 text-white shadow-sm hover:bg-red-700 disabled:bg-red-600",
  "danger-ghost":
    "text-red-600 hover:bg-red-50 hover:text-red-700 dark:text-red-400 dark:hover:bg-red-500/10 dark:hover:text-red-300",
  ghost: "text-fg-muted hover:bg-surface-muted hover:text-fg",
};

const SIZES: Record<Size, string> = {
  sm: "h-8 gap-1.5 px-3 text-xs",
  md: "h-10 gap-2 px-4 text-sm",
};

/** A button that defaults to type="button" (pass type="submit" in forms). While
 * `loading` it shows a spinner in place of its icon and can't be clicked again. */
export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  icon,
  className,
  children,
  disabled,
  ...props
}: ComponentProps<"button"> & {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  icon?: ReactNode;
}) {
  return (
    <button
      type="button"
      {...props}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cx(
        "inline-flex cursor-pointer items-center justify-center whitespace-nowrap rounded-lg font-medium transition-colors duration-150",
        "disabled:cursor-not-allowed disabled:opacity-50",
        VARIANTS[variant],
        SIZES[size],
        className,
      )}
    >
      {loading ? <Spinner /> : icon}
      {children}
    </button>
  );
}

/** A panel holding one area of the portal, e.g. the Daraz connection. */
export function Card({ children }: { children: ReactNode }) {
  return (
    <section className="rounded-xl bg-surface shadow-xs ring-1 ring-line dark:shadow-none">{children}</section>
  );
}

/** A card's title row: icon, title, description, and something on the right (`aside`). */
export function CardHeader({
  icon,
  title,
  description,
  aside,
}: {
  icon?: ReactNode;
  title: string;
  description?: ReactNode;
  aside?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-start gap-3.5 border-b border-line px-5 py-4">
      {icon && (
        <div className="flex size-9 items-center justify-center rounded-lg bg-brand-50 text-brand-600 ring-1 ring-brand-100 dark:bg-brand-500/10 dark:text-brand-300 dark:ring-brand-500/20">
          {icon}
        </div>
      )}
      <div className="min-w-0 flex-1">
        <h2 className="text-base font-semibold text-fg">{title}</h2>
        {description && <p className="mt-0.5 text-sm leading-relaxed text-fg-muted">{description}</p>}
      </div>
      {aside}
    </header>
  );
}

export type Tone = "success" | "warning" | "danger" | "neutral" | "brand" | "gold";

const BADGE_TONES: Record<Tone, { badge: string; dot: string }> = {
  success: {
    badge: "bg-emerald-50 text-emerald-700 ring-emerald-600/20 dark:bg-emerald-500/10 dark:text-emerald-400 dark:ring-emerald-500/25",
    dot: "bg-emerald-500",
  },
  warning: {
    badge: "bg-amber-50 text-amber-800 ring-amber-600/20 dark:bg-amber-500/10 dark:text-amber-300 dark:ring-amber-500/25",
    dot: "bg-amber-500",
  },
  danger: {
    badge: "bg-red-50 text-red-700 ring-red-600/20 dark:bg-red-500/10 dark:text-red-400 dark:ring-red-500/25",
    dot: "bg-red-500",
  },
  neutral: { badge: "bg-surface-muted text-fg-muted ring-line-strong", dot: "bg-fg-muted" },
  brand: {
    badge: "bg-brand-50 text-brand-700 ring-brand-600/20 dark:bg-brand-500/10 dark:text-brand-300 dark:ring-brand-500/25",
    dot: "bg-brand-500",
  },
  // A muted yellow, not the amber of `warning`: nothing needs attention.
  gold: {
    badge: "bg-yellow-50 text-yellow-800 ring-yellow-200 dark:bg-yellow-500/10 dark:text-yellow-200 dark:ring-yellow-500/25",
    dot: "bg-yellow-500",
  },
};

/** A status pill, e.g. "Active" or "Bot not admin". `title`: a hover explanation. */
export function Badge({ tone, title, children }: { tone: Tone; title?: string; children: ReactNode }) {
  return (
    <span
      title={title}
      className={cx(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset",
        BADGE_TONES[tone].badge,
      )}
    >
      <span className={cx("size-1.5 rounded-full", BADGE_TONES[tone].dot)} />
      {children}
    </span>
  );
}

const ALERT_TONES = {
  error: {
    box: "bg-red-50 text-red-800 ring-red-200 dark:bg-red-500/10 dark:text-red-300 dark:ring-red-500/25",
    icon: Icon.AlertCircle,
    role: "alert",
  },
  warning: {
    box: "bg-amber-50 text-amber-900 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-200 dark:ring-amber-500/25",
    icon: Icon.AlertTriangle,
    role: "alert",
  },
  success: {
    box: "bg-emerald-50 text-emerald-800 ring-emerald-200 dark:bg-emerald-500/10 dark:text-emerald-300 dark:ring-emerald-500/25",
    icon: Icon.CheckCircle,
    role: "status",
  },
} as const;

/** A message box. Errors and warnings are announced at once (role=alert); successes
 * politely (role=status). */
export function Alert({
  tone,
  title,
  children,
}: {
  tone: keyof typeof ALERT_TONES;
  title?: string;
  children: ReactNode;
}) {
  const { box, icon: AlertIcon, role } = ALERT_TONES[tone];
  return (
    <div role={role} className={cx("flex gap-3 rounded-lg p-3.5 text-sm ring-1 ring-inset", box)}>
      <AlertIcon className="mt-0.5" />
      <div className="min-w-0 flex-1 leading-relaxed">
        {title && <p className="font-semibold">{title}</p>}
        <div className={cx(title && "mt-0.5")}>{children}</div>
      </div>
    </div>
  );
}

// outline-hidden, not outline-none: it keeps a transparent outline that forced-colors
// mode (Windows high contrast) still draws, where the box-shadow ring disappears.
const FIELD =
  "block w-full rounded-lg border-0 bg-surface px-3 text-sm text-fg shadow-xs ring-1 ring-inset ring-line-strong placeholder:text-fg-muted/70 transition-shadow focus:outline-hidden focus:ring-2 focus:ring-brand-500 disabled:bg-surface-muted";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input {...props} className={cx(FIELD, "h-10", className)} />;
}

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return <textarea {...props} className={cx(FIELD, "py-2.5", className)} />;
}

/** A numbered circle for step-by-step instructions. */
export function StepNumber({ n, muted = false }: { n: number; muted?: boolean }) {
  return (
    <span
      aria-hidden="true"
      className={cx(
        "flex shrink-0 items-center justify-center rounded-full font-semibold",
        muted ? "size-5 bg-surface-muted text-[11px] text-fg-muted ring-1 ring-line" : "size-6 bg-brand-600 text-xs text-white",
      )}
    >
      {n}
    </span>
  );
}

/** A destructive action that asks first, inline (browser dialogs would block the page).
 * Keyboard focus moves to Cancel when it asks, and back to the trigger on Cancel. It
 * closes by itself when `disabled` turns on, i.e. when another action starts. */
export function ConfirmButton({
  label,
  question,
  confirmLabel,
  onConfirm,
  loading = false,
  disabled = false,
  size = "md",
  icon,
}: {
  label: string;
  question: string;
  confirmLabel: string;
  onConfirm: () => void;
  loading?: boolean;
  disabled?: boolean;
  size?: Size;
  icon?: ReactNode;
}) {
  const [asking, setAsking] = useState(false);
  const [restoreFocus, setRestoreFocus] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (disabled) setAsking(false);
  }, [disabled]);

  useEffect(() => {
    if (!asking && restoreFocus) {
      trigger.current?.focus();
      setRestoreFocus(false);
    }
  }, [asking, restoreFocus]);

  if (asking) {
    return (
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="mr-1 text-sm text-fg-soft">{question}</span>
        <Button
          variant="ghost"
          size={size}
          autoFocus
          onClick={() => {
            setAsking(false);
            setRestoreFocus(true);
          }}
        >
          Cancel
        </Button>
        <Button
          variant="danger"
          size={size}
          onClick={() => {
            setAsking(false);
            onConfirm();
          }}
        >
          {confirmLabel}
        </Button>
      </div>
    );
  }

  return (
    <Button
      ref={trigger}
      variant="danger-ghost"
      size={size}
      icon={icon}
      loading={loading}
      disabled={disabled}
      onClick={() => setAsking(true)}
    >
      {label}
    </Button>
  );
}

/** A timestamp in the operator's locale, or "Never". */
export function formatDate(at: string | null): string {
  if (!at) return "Never";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(at),
  );
}

/** A spinner with a label, for a card whose data is still loading. */
export function LoadingRow({ label }: { label: string }) {
  return (
    <div className="flex items-center gap-2 px-5 py-6 text-sm text-fg-muted">
      <Spinner />
      {label}
    </div>
  );
}
