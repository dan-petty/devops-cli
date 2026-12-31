import { ref } from "vue";

export type ThemeChoice = "system" | "light" | "dark";

const STORAGE_KEY = "devops-cli-review-theme";
export const currentTheme = ref<ThemeChoice>("system");
export const themeRevision = ref(0);

function readStoredTheme(): ThemeChoice {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "light" || saved === "dark" || saved === "system") {
      return saved;
    }
  } catch {
    // Ignore restricted storage on file:// or private browsing.
  }
  return "system";
}

export function applyTheme(choice: ThemeChoice, persist = true): void {
  currentTheme.value = choice;
  const root = document.documentElement;
  if (choice === "light" || choice === "dark") {
    root.setAttribute("data-theme", choice);
    root.classList.toggle("dark", choice === "dark");
  } else {
    root.removeAttribute("data-theme");
    const prefersDark =
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-color-scheme: dark)").matches;
    root.classList.toggle("dark", prefersDark);
  }
  if (persist) {
    try {
      window.localStorage.setItem(STORAGE_KEY, choice);
    } catch {
      // Ignore restricted storage.
    }
  }
  themeRevision.value += 1;
}

export function initTheme(): void {
  const explicit = document.documentElement.getAttribute("data-theme");
  if (explicit === "light" || explicit === "dark") {
    applyTheme(explicit, false);
  } else {
    applyTheme(readStoredTheme(), false);
  }

  if (typeof window.matchMedia === "function") {
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onMedia = () => {
      if (currentTheme.value === "system") {
        applyTheme("system", false);
      }
    };
    if (typeof mq.addEventListener === "function") {
      mq.addEventListener("change", onMedia);
    }
  }

  const observer = new MutationObserver(() => {
    const attr = document.documentElement.getAttribute("data-theme");
    const next: ThemeChoice = attr === "light" || attr === "dark" ? attr : "system";
    if (next !== currentTheme.value) {
      currentTheme.value = next;
    }
    const isDark =
      attr === "dark" ||
      (attr !== "light" &&
        typeof window.matchMedia === "function" &&
        window.matchMedia("(prefers-color-scheme: dark)").matches);
    document.documentElement.classList.toggle("dark", isDark);
    themeRevision.value += 1;
  });
  observer.observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["data-theme"],
  });
}

export interface ChartPalette {
  bg: string;
  fg: string;
  muted: string;
  grid: string;
  surface: string;
  border: string;
  sans: string;
  colors: Record<string, string>;
}

export function resolveChartPalette(): ChartPalette {
  const cs = getComputedStyle(document.documentElement);
  const read = (name: string) => cs.getPropertyValue(name).trim();
  return {
    bg: read("--color-bg"),
    fg: read("--color-fg"),
    muted: read("--color-fg-muted"),
    grid: read("--color-border"),
    surface: read("--color-surface"),
    border: read("--color-border-strong"),
    sans: read("--font-family-sans"),
    colors: {
      fg: read("--color-fg"),
      accent: read("--color-accent"),
      ok: read("--color-status-ok"),
      warn: read("--color-status-warn"),
      fail: read("--color-status-error"),
      error: read("--color-status-error"),
      info: read("--color-status-info"),
      neutral: read("--color-data-neutral"),
      muted: read("--color-fg-muted"),
      cat1: read("--color-data-cat-1"),
      cat2: read("--color-data-cat-2"),
      cat3: read("--color-data-cat-3"),
      // Only a stored page of an earlier version names these three keys (DESIGN.md C7).
      cat4: read("--color-data-div-1"),
      cat5: read("--color-data-div-9"),
      cat6: read("--color-amber"),
    },
  };
}
