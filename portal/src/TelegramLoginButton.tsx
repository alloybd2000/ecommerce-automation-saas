import { useEffect, useRef } from "react";
import type { TelegramLoginData } from "./api";

declare global {
  interface Window {
    onTelegramAuth?: (user: TelegramLoginData) => void;
  }
}

/** Telegram's Login Widget. It only works on the domain registered for the bot with
 * @BotFather (/setdomain). https://core.telegram.org/widgets/login */
export function TelegramLoginButton({
  botUsername,
  onAuth,
}: {
  botUsername: string;
  onAuth: (user: TelegramLoginData) => void;
}) {
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    window.onTelegramAuth = onAuth;
    const script = document.createElement("script");
    script.src = "https://telegram.org/js/telegram-widget.js?22";
    script.async = true;
    script.dataset.telegramLogin = botUsername;
    script.dataset.size = "large";
    script.dataset.onauth = "onTelegramAuth(user)";
    // Lets the bot message the operator first (previews and alerts).
    script.dataset.requestAccess = "write";
    const target = container.current;
    target?.appendChild(script);
    return () => {
      target?.replaceChildren();
      delete window.onTelegramAuth;
    };
  }, [botUsername, onAuth]);

  return <div ref={container} />;
}
