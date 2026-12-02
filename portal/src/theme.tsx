import { useEffect, useState } from "react";
import { Icon } from "./ui";

type Theme = "light" | "dark" | "system";

// index.html reads the same key before React loads, so a dark page never flashes white.
const STORAGE_KEY = "portal-theme";
const DARK_QUERY = "(prefers-color-scheme: dark)";

function stored(): Theme {
  const value = localStorage.getItem(STORAGE_KEY);
  return value === "light" || value === "dark" ? value : "system";
}

function apply(theme: Theme) {
  const dark = theme === "dark" || (theme === "system" && matchMedia(DARK_QUERY).matches);
  document.documentElement.classList.toggle("dark", dark);
}

/** The operator's theme choice, remembered in this browser. "system" follows the OS,
 * live. */
function useTheme(): [Theme, (theme: Theme) => void] {
  const [theme, setTheme] = useState<Theme>(stored);

  useEffect(() => {
    apply(theme);
    if (theme === "system") localStorage.removeItem(STORAGE_KEY);
    else localStorage.setItem(STORAGE_KEY, theme);
    if (theme !== "system") return;
    const query = matchMedia(DARK_QUERY);
    const follow = () => apply("system");
    query.addEventListener("change", follow);
    return () => query.removeEventListener("change", follow);
  }, [theme]);

  return [theme, setTheme];
}

const OPTIONS = [
  { value: "light", label: "Light theme", icon: Icon.Sun },
  { value: "system", label: "System theme", icon: Icon.Monitor },
  { value: "dark", label: "Dark theme", icon: Icon.Moon },
] as const;

/** Light / system / dark switch. */
export function ThemeToggle() {
  const [theme, setTheme] = useTheme();
  return (
    <div role="group" aria-label="Theme" className="inline-flex rounded-lg bg-surface-muted p-0.5 ring-1 ring-line">
      {OPTIONS.map(({ value, label, icon: OptionIcon }) => (
        <button
          key={value}
          type="button"
          title={label}
          aria-label={label}
          aria-pressed={theme === value}
          onClick={() => setTheme(value)}
          className={`flex size-7 cursor-pointer items-center justify-center rounded-md transition-colors ${
            theme === value ? "bg-surface text-fg shadow-xs ring-1 ring-line" : "text-fg-muted hover:text-fg"
          }`}
        >
          <OptionIcon className="size-3.5" />
        </button>
      ))}
    </div>
  );
}
