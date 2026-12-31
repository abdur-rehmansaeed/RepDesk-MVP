// Dark or light, remembered on this device only. Light unless someone chose dark.
const KEY = "theme";

/** Runs in the page's head, before anything is drawn, so a dark page never flashes white. */
export const THEME_SCRIPT = `try{if(localStorage.getItem("${KEY}")==="dark")document.documentElement.dataset.theme="dark"}catch{}`;

export function toggleTheme(): void {
  const root = document.documentElement;
  const dark = root.dataset.theme !== "dark";
  if (dark) root.dataset.theme = "dark";
  else delete root.dataset.theme;
  try {
    localStorage.setItem(KEY, dark ? "dark" : "light");
  } catch {
    // Storage is blocked: the choice lasts until the page is closed.
  }
}
