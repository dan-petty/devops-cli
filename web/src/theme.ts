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
  const get = (name: string, fallback: string) => {
    const value = cs.getPropertyValue(name).trim();
    return value || fallback;
  };
  const isDark = document.documentElement.classList.contains("dark");
  return {
    fg: get("--text-color-default", isDark ? "#e5e7eb" : "#1f2937"),
    muted: get("--text-color-muted", isDark ? "#9ca3af" : "#4b5563"),
    grid: get("--border-color-subtle", isDark ? "rgba(156,163,175,0.22)" : "rgba(107,114,128,0.2)"),
    surface: get("--background-color-default", isDark ? "#111827" : "#ffffff"),
    border: get("--border-color-default", isDark ? "#374151" : "#d1d5db"),
    sans: get("--font-sans", "system-ui, sans-serif"),
    colors: {
      accent: get("--color-primary", "#3b82f6"),
      ok: get("--color-success", "#10b981"),
      warn: get("--color-warning", "#f59e0b"),
      fail: get("--color-danger", "#ef4444"),
      error: get("--color-danger", "#ef4444"),
      info: get("--color-info", "#0ea5e9"),
      neutral: get("--text-color-muted", "#6b7280"),
      muted: get("--text-color-muted", "#6b7280"),
      cat1: get("--color-primary", "#3b82f6"),
      cat2: get("--color-success", "#10b981"),
      cat3: get("--color-secondary", "#8b5cf6"),
      cat4: get("--color-warning", "#f59e0b"),
      cat5: get("--color-info", "#0ea5e9"),
      cat6: get("--color-danger", "#ef4444"),
    },
  };
}
