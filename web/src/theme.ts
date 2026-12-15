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
    fg: get("--text-color-default", isDark ? "#e2e8f0" : "#1e293b"),
    muted: get("--text-color-muted", isDark ? "#94a3b8" : "#64748b"),
    grid: isDark ? "rgba(148, 163, 184, 0.14)" : "rgba(100, 116, 139, 0.14)",
    surface: get("--background-color-default", isDark ? "#0f172a" : "#ffffff"),
    border: isDark ? "rgba(148, 163, 184, 0.24)" : "rgba(100, 116, 139, 0.22)",
    sans: get("--font-sans", "system-ui, sans-serif"),
    // Curated, desaturated executive palette (light & dark tuned, non-bubbly).
    colors: isDark
      ? {
          accent: "#6096d6",
          ok: "#52b788",
          warn: "#d9a441",
          fail: "#e06c75",
          error: "#e06c75",
          info: "#56b6c2",
          neutral: "#94a3b8",
          muted: "#94a3b8",
          cat1: "#6096d6",
          cat2: "#52b788",
          cat3: "#9d8df1",
          cat4: "#d9a441",
          cat5: "#56b6c2",
          cat6: "#e06c75",
        }
      : {
          accent: "#2c5282",
          ok: "#266b4b",
          warn: "#b7791f",
          fail: "#a62b2b",
          error: "#a62b2b",
          info: "#2c7a7b",
          neutral: "#64748b",
          muted: "#64748b",
          cat1: "#2c5282",
          cat2: "#266b4b",
          cat3: "#553c9a",
          cat4: "#b7791f",
          cat5: "#2c7a7b",
          cat6: "#a62b2b",
        },
  };
}
