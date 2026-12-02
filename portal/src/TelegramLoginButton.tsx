import { useEffect, useState } from "react";
import type { TelegramLoginData } from "./api";
import { Icon, Spinner } from "./ui";

declare global {
  interface Window {
    Telegram?: {
      Login: {
        /** Opens Telegram's login popup. Calls back with the signed login data, or with
         * something falsy when the popup closes without logging in. */
        auth: (
          options: { bot_id: number; request_access?: "write" },
          callback: (data: TelegramLoginData | false | undefined) => void,
        ) => void;
      };
    };
  }
}

const WIDGET_SCRIPT = "https://telegram.org/js/telegram-widget.js?22";

let scriptLoading: Promise<void> | null = null;

/** Telegram's widget script, loaded once. It's what defines window.Telegram.Login. */
function loadWidgetScript(): Promise<void> {
  scriptLoading ??= new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = WIDGET_SCRIPT;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => {
      scriptLoading = null; // let a later render try again
      reject(new Error("Telegram's login script didn't load"));
    };
    document.head.appendChild(script);
  });
  return scriptLoading;
}

/** Our own "Log in with Telegram" button, styled like the rest of the portal. It opens
 * the same Telegram login popup as the official Login Widget, through the widget
 * script's JS API, so the login data and its signature are exactly the widget's. Like the
 * widget, it only works on the domain registered for the bot with @BotFather
 * (/setdomain): elsewhere Telegram's popup says "Bot domain invalid".
 * https://core.telegram.org/widgets/login */
export function TelegramLoginButton({
  botId,
  onAuth,
}: {
  botId: number;
  onAuth: (user: TelegramLoginData) => void;
}) {
  const [ready, setReady] = useState(false);
  const [loadFailed, setLoadFailed] = useState(false);
  const [waiting, setWaiting] = useState(false);

  useEffect(() => {
    let current = true;
    loadWidgetScript()
      .then(() => current && setReady(true))
      .catch(() => current && setLoadFailed(true));
    return () => {
      current = false;
    };
  }, []);

  const logIn = () => {
    const login = window.Telegram?.Login;
    if (!login) return;
    setWaiting(true);
    // request_access "write" lets the bot message the operator first (previews, alerts).
    login.auth({ bot_id: botId, request_access: "write" }, (data) => {
      setWaiting(false);
      if (data) onAuth(data);
    });
  };

  if (loadFailed) {
    return (
      <p role="alert" className="text-sm text-red-700 dark:text-red-400">
        Telegram's login couldn't load. Check your connection, then reload the page.
      </p>
    );
  }

  return (
    <button
      type="button"
      onClick={logIn}
      // While the popup is open: Telegram calls back when it closes, so this can't stick.
      disabled={!ready || waiting}
      aria-busy={waiting || undefined}
      className="inline-flex h-11 w-full cursor-pointer items-center justify-center gap-2.5 rounded-lg bg-telegram px-5 text-sm font-semibold text-white shadow-sm transition-colors duration-150 hover:bg-telegram-dark focus-visible:outline-telegram disabled:cursor-wait disabled:opacity-70"
    >
      {waiting || !ready ? <Spinner className="size-5" /> : <Icon.Telegram />}
      {waiting ? "Waiting for Telegram…" : "Log in with Telegram"}
    </button>
  );
}
