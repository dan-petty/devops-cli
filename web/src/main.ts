import "./styles.css";
import "@hummingbirdui/hummingbird";
import { createApp, h, watch } from "vue";
import { renderChartCanvas, type ChartSpec } from "./chartRenderer";
import OpenUiExecutiveSlot from "./components/OpenUiExecutiveSlot.vue";
import StoreIndexApp, { type StoreIndexPayload } from "./components/StoreIndexApp.vue";
import ThemeSwitcher from "./components/ThemeSwitcher.vue";
import WorkBreakdownTabs from "./components/WorkBreakdownTabs.vue";
import { buildOpenUiSystemPrompt, devopsUiLibrary } from "./openui/library";
import { applyTheme, initTheme, themeRevision } from "./theme";

function readJsonScript<T>(id: string): T | null {
  const el = document.getElementById(id);
  if (!el) return null;
  try {
    return JSON.parse(el.textContent || "null") as T;
  } catch {
    return null;
  }
}

function hydrateCharts(): void {
  const specs = readJsonScript<ChartSpec[]>("review-charts-data");
  if (!specs || !Array.isArray(specs)) return;
  const instances = new Map<string, any>();

  const mountAll = () => {
    for (const spec of specs) {
      if (!spec || !spec.id) continue;
      const canvas = document.querySelector<HTMLCanvasElement>(
        `canvas[data-chart-id="${spec.id}"]`,
      );
      if (!canvas) continue;
      const prev = instances.get(spec.id);
      if (prev) {
        prev.destroy();
        instances.delete(spec.id);
      }
      const wrap = canvas.closest<HTMLElement>(".chart-canvas-wrap");
      if (wrap) {
        if (spec.kind === "horizontal-bar" || spec.kind === "stacked-horizontal") {
          const rows = Math.max(1, (spec.labels || []).length);
          wrap.style.height = `${Math.max(220, Math.min(460, rows * 32 + 64))}px`;
        } else {
          wrap.style.height = "260px";
        }
      }
      try {
        const inst = renderChartCanvas(canvas, spec);
        if (inst) {
          instances.set(spec.id, inst);
          const card = canvas.closest("figure, .chart-card, .card");
          card?.querySelectorAll(".chart-fallback").forEach((n) => {
            const el = n as HTMLElement;
            el.hidden = true;
            el.style.display = "none";
          });
        }
      } catch (err) {
        console.error(`Failed to render chart ${spec.id}:`, err);
      }
    }
  };

  mountAll();
  watch(themeRevision, mountAll);
}

function hydrateReviewPage(): void {
  hydrateCharts();

  const themeSlot = document.getElementById("devops-theme-switcher");
  if (themeSlot) {
    try {
      createApp(ThemeSwitcher).mount(themeSlot);
    } catch (err) {
      console.error("Failed to mount theme switcher:", err);
    }
  }

  const pageData = readJsonScript<{
    openui_lang?: string;
    narratives?: Array<{ kind: string; source: string; model_name?: string | null; text: string }>;
    summary_text?: string;
    work_breakdown?: {
      issues: any[];
      pulls: any[];
      releases: any[];
      labels: any[];
    };
  }>("review-page-data");

  const openuiSlot = document.getElementById("devops-openui-slot");
  if (openuiSlot && pageData && (pageData.openui_lang || pageData.narratives?.length)) {
    try {
      createApp({
        render: () =>
          h(OpenUiExecutiveSlot, {
            openuiLang: pageData.openui_lang,
            narratives: pageData.narratives,
            summaryText: pageData.summary_text,
          }),
      }).mount(openuiSlot);
    } catch (err) {
      console.error("Failed to mount OpenUI narrative slot:", err);
    }
  }

  const workSlot = document.getElementById("devops-work-breakdown-app");
  if (workSlot && pageData?.work_breakdown) {
    const wb = pageData.work_breakdown;
    if (wb.issues.length || wb.pulls.length || wb.releases.length || wb.labels.length) {
      try {
        createApp({
          render: () =>
            h(WorkBreakdownTabs, {
              issues: wb.issues,
              pulls: wb.pulls,
              releases: wb.releases,
              labels: wb.labels,
            }),
        }).mount(workSlot);
      } catch (err) {
        console.error("Failed to mount work breakdown tabs:", err);
      }
    }
  }
}

function hydrateStoreIndexPage(): void {
  const root = document.getElementById("devops-ui-root");
  const payload = readJsonScript<StoreIndexPayload>("store-index-data");
  if (!root || !payload) return;
  createApp({
    render: () => h(StoreIndexApp, { payload }),
  }).mount(root);
}

export function boot(): void {
  initTheme();
  const root = document.getElementById("devops-ui-root");
  const mode = root?.getAttribute("data-ui-mode");
  if (mode === "index") {
    hydrateStoreIndexPage();
  } else {
    hydrateReviewPage();
  }
}

if (typeof document !== "undefined") {
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot, { once: true });
  } else {
    boot();
  }
}

export const library = devopsUiLibrary;
export { applyTheme, buildOpenUiSystemPrompt, hydrateCharts };
