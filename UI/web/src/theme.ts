import { useEffect, useState } from "react";

export type ThemeChoice = "auto" | "light" | "dark";

const KEY = "tan-ui-theme";
const ORDER: ThemeChoice[] = ["auto", "light", "dark"];

function read(): ThemeChoice {
  const fromQuery = new URLSearchParams(window.location.search).get("theme");
  if (fromQuery === "light" || fromQuery === "dark" || fromQuery === "auto") return fromQuery;
  try {
    const stored = window.localStorage.getItem(KEY);
    if (stored === "light" || stored === "dark" || stored === "auto") return stored;
  } catch {
    // storage can be unavailable (kiosk profiles, private windows)
  }
  return "auto";
}

function apply(theme: ThemeChoice): void {
  const root = document.documentElement;
  if (theme === "auto") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", theme);
}

/** Call before the first render so a kiosk opened with ?theme=dark never flashes light. */
export function applyInitialTheme(): void {
  apply(read());
}

/** `?theme=dark` wins (handy for kiosk launch URLs); otherwise the last choice. */
export function useTheme(): { theme: ThemeChoice; cycle: () => void } {
  const [theme, setTheme] = useState<ThemeChoice>(read);

  useEffect(() => {
    apply(theme);
    try {
      window.localStorage.setItem(KEY, theme);
    } catch {
      // ignore
    }
  }, [theme]);

  return { theme, cycle: () => setTheme((t) => ORDER[(ORDER.indexOf(t) + 1) % ORDER.length]) };
}
