/* Project review interactive runtime: Chart.js visualizations, theme sync, and table filters. */
(function () {
  "use strict";

  const THEME_STORAGE_KEY = "devops-review-theme";
  const chartInstances = new Map();

  function readTokens() {
    const styles = getComputedStyle(document.documentElement);
    const get = (name, fallback) => {
      const value = styles.getPropertyValue(name).trim();
      return value || fallback;
    };
    return {
      bg: get("--color-bg", "#ffffff"),
      surface: get("--color-surface", "#f6f6f3"),
      border: get("--color-border", "#dcdcd6"),
      borderStrong: get("--color-border-strong", "#86867f"),
      fg: get("--color-fg", "#1c1c1a"),
      fgMuted: get("--color-fg-muted", "#5f5f59"),
      accent: get("--color-accent", "#0b6e8a"),
      ok: get("--color-status-ok", "#007a5e"),
      warn: get("--color-status-warn", "#946200"),
      error: get("--color-status-error", "#b3261e"),
      cat1: get("--color-data-cat-1", "#a463f2"),
      cat2: get("--color-data-cat-2", "#e7298a"),
      cat3: get("--color-data-cat-3", "#002d9c"),
      neutral: get("--color-data-neutral", "#5f5f59"),
      sans: get("--font-family-sans", "system-ui, sans-serif"),
      mono: get("--font-family-mono", "ui-monospace, monospace"),
    };
  }

  function resolveColor(role, tokens) {
    const map = {
      accent: tokens.accent,
      cat1: tokens.cat1,
      cat2: tokens.cat2,
      cat3: tokens.cat3,
      neutral: tokens.neutral,
      ok: tokens.ok,
      warn: tokens.warn,
      error: tokens.error,
      fg: tokens.fg,
      muted: tokens.fgMuted,
    };
    return map[role] || tokens.cat1;
  }

  function withAlpha(color, alpha) {
    if (color.startsWith("#") && (color.length === 7 || color.length === 4)) {
      let hex = color.slice(1);
      if (hex.length === 3) {
        hex = hex[0] + hex[0] + hex[1] + hex[1] + hex[2] + hex[2];
      }
      const r = parseInt(hex.slice(0, 2), 16);
      const g = parseInt(hex.slice(2, 4), 16);
      const b = parseInt(hex.slice(4, 6), 16);
      return `rgba(${r}, ${g}, ${b}, ${alpha})`;
    }
    return color;
  }

  const referenceLinePlugin = {
    id: "reviewReferenceLines",
    afterDatasetsDraw(chart, _args, pluginOptions) {
      const lines = (pluginOptions && pluginOptions.lines) || [];
      if (!lines.length) return;
      const { ctx, chartArea, scales } = chart;
      const tokens = readTokens();
      ctx.save();
      for (const ref of lines) {
        const axis = ref.axis === "x" ? scales.x : scales.y;
        if (!axis) continue;
        const pos = axis.getPixelForValue(ref.value);
        const color = resolveColor(ref.color || "muted", tokens);
        ctx.strokeStyle = color;
        ctx.lineWidth = 1.5;
        ctx.setLineDash([5, 4]);
        ctx.beginPath();
        if (ref.axis === "x") {
          if (pos < chartArea.left || pos > chartArea.right) continue;
          ctx.moveTo(pos, chartArea.top);
          ctx.lineTo(pos, chartArea.bottom);
        } else {
          if (pos < chartArea.top || pos > chartArea.bottom) continue;
          ctx.moveTo(chartArea.left, pos);
          ctx.lineTo(chartArea.right, pos);
        }
        ctx.stroke();
        ctx.setLineDash([]);
        if (ref.label) {
          ctx.font = `600 12px ${tokens.sans}`;
          ctx.fillStyle = color;
          const textX = ref.axis === "x" ? Math.min(pos + 6, chartArea.right - 90) : chartArea.left + 6;
          const textY = ref.axis === "x" ? chartArea.top + 14 : Math.max(pos - 6, chartArea.top + 14);
          ctx.lineWidth = 3;
          ctx.strokeStyle = tokens.bg;
          ctx.strokeText(ref.label, textX, textY);
          ctx.fillText(ref.label, textX, textY);
        }
      }
      ctx.restore();
    },
  };

  const intervalWhiskerPlugin = {
    id: "reviewIntervalWhiskers",
    afterDatasetsDraw(chart, _args, pluginOptions) {
      const intervals = (pluginOptions && pluginOptions.intervals) || [];
      if (!intervals.length) return;
      const { ctx, scales } = chart;
      const tokens = readTokens();
      const xAxis = scales.x;
      const yAxis = scales.y;
      if (!xAxis || !yAxis) return;
      ctx.save();
      ctx.strokeStyle = tokens.borderStrong;
      ctx.lineWidth = 2;
      for (const item of intervals) {
        if (item.low == null || item.high == null) continue;
        const y = yAxis.getPixelForValue(item.index);
        const x1 = xAxis.getPixelForValue(item.low);
        const x2 = xAxis.getPixelForValue(item.high);
        ctx.beginPath();
        ctx.moveTo(x1, y);
        ctx.lineTo(x2, y);
        ctx.moveTo(x1, y - 4);
        ctx.lineTo(x1, y + 4);
        ctx.moveTo(x2, y - 4);
        ctx.lineTo(x2, y + 4);
        ctx.stroke();
      }
      ctx.restore();
    },
  };

  function formatTickValue(value, unit) {
    if (typeof value !== "number" || !Number.isFinite(value)) return String(value);
    if (unit === "%") return `${value.toFixed(value % 1 === 0 ? 0 : 1)}%`;
    if (unit === "s") {
      if (value >= 60) {
        const mins = value / 60;
        return `${mins.toFixed(mins >= 10 ? 0 : 1)}m`;
      }
      return `${value.toFixed(value % 1 === 0 ? 0 : 1)}s`;
    }
    if (unit === "USD") return `$${value.toFixed(2)}`;
    return new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(value);
  }

  function buildChartConfig(spec, tokens) {
    const kind = spec.kind || "bar";
    const isHorizontal = kind === "horizontal-bar" || kind === "dot-interval" || kind === "stacked-horizontal";
    const isStacked = kind === "stacked-bar" || kind === "stacked-horizontal";
    const chartType = kind === "line" ? "line" : "bar";
    const unit = spec.unit || "";

    const datasets = (spec.datasets || []).map((ds, idx) => {
      const role = ds.color || ["cat1", "cat2", "cat3", "neutral"][idx % 4];
      const baseColor = resolveColor(role, tokens);
      const isLineDs = ds.type === "line" || chartType === "line";
      const common = {
        label: ds.label || "Series",
        data: ds.data || [],
        borderColor: baseColor,
        backgroundColor: isLineDs ? withAlpha(baseColor, 0.14) : withAlpha(baseColor, 0.85),
        borderWidth: isLineDs ? 2 : 1,
      };
      if (ds.type) common.type = ds.type;
      if (ds.dashed) common.borderDash = [6, 4];
      if (isLineDs) {
        common.tension = 0.2;
        common.pointRadius = 3;
        common.pointHoverRadius = 5;
        common.fill = Boolean(ds.fill);
      } else if (kind === "dot-interval") {
        common.type = "scatter";
        common.pointRadius = 5;
        common.pointHoverRadius = 7;
        common.backgroundColor = baseColor;
      } else {
        common.borderRadius = 2;
        common.maxBarThickness = 34;
      }
      if (ds.yAxisID) common.yAxisID = ds.yAxisID;
      return common;
    });

    const valueAxisKey = isHorizontal ? "x" : "y";
    const categoryAxisKey = isHorizontal ? "y" : "x";
    const scales = {
      [categoryAxisKey]: {
        type: "category",
        stacked: isStacked,
        grid: { display: false },
        border: { color: tokens.borderStrong },
        ticks: {
          color: tokens.fgMuted,
          font: { family: tokens.sans, size: 12 },
          maxRotation: 35,
          autoSkip: true,
        },
        title: spec.categoryTitle
          ? {
              display: true,
              text: spec.categoryTitle,
              color: tokens.fgMuted,
              font: { family: tokens.sans, size: 12, weight: "600" },
            }
          : { display: false },
      },
      [valueAxisKey]: {
        stacked: isStacked,
        beginAtZero: spec.beginAtZero !== false,
        suggestedMax: spec.suggestedMax,
        suggestedMin: spec.suggestedMin,
        grid: { color: tokens.border, lineWidth: 1 },
        border: { color: tokens.borderStrong },
        ticks: {
          color: tokens.fgMuted,
          font: { family: tokens.sans, size: 12 },
          callback: (val) => formatTickValue(val, unit),
        },
        title: spec.valueTitle
          ? {
              display: true,
              text: spec.valueTitle,
              color: tokens.fgMuted,
              font: { family: tokens.sans, size: 12, weight: "600" },
            }
          : { display: false },
      },
    };

    return {
      type: kind === "dot-interval" ? "scatter" : chartType,
      data: {
        labels: spec.labels || [],
        datasets,
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        indexAxis: isHorizontal ? "y" : "x",
        animation: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: {
            display: datasets.length > 1,
            position: "top",
            align: "start",
            labels: {
              color: tokens.fg,
              font: { family: tokens.sans, size: 12 },
              boxWidth: 12,
              usePointStyle: true,
            },
          },
          tooltip: {
            backgroundColor: tokens.surface,
            titleColor: tokens.fg,
            bodyColor: tokens.fg,
            borderColor: tokens.borderStrong,
            borderWidth: 1,
            padding: 10,
            titleFont: { family: tokens.sans, size: 13, weight: "600" },
            bodyFont: { family: tokens.mono, size: 12 },
            callbacks: {
              label(ctx) {
                const raw = isHorizontal ? ctx.parsed.x : ctx.parsed.y;
                return `${ctx.dataset.label}: ${formatTickValue(raw, unit)}`;
              },
            },
          },
          reviewReferenceLines: { lines: spec.referenceLines || [] },
          reviewIntervalWhiskers: { intervals: spec.intervals || [] },
        },
        scales,
      },
      plugins: [referenceLinePlugin, intervalWhiskerPlugin],
    };
  }

  function renderAllCharts() {
    if (typeof window.Chart === "undefined") return;
    const payloadEl = document.getElementById("review-charts-data");
    if (!payloadEl) return;
    let specs;
    try {
      specs = JSON.parse(payloadEl.textContent || "[]");
    } catch (_err) {
      return;
    }
    const tokens = readTokens();
    for (const spec of specs) {
      const canvas = document.querySelector(`canvas[data-chart-id="${CSS.escape(spec.id)}"]`);
      if (!canvas) continue;
      const existing = chartInstances.get(spec.id);
      if (existing) {
        existing.destroy();
      }
      const config = buildChartConfig(spec, tokens);
      const instance = new window.Chart(canvas.getContext("2d"), config);
      chartInstances.set(spec.id, instance);
      const fallback = canvas.parentElement && canvas.parentElement.querySelector(".chart-fallback");
      if (fallback) fallback.hidden = true;
    }
  }

  function applyTheme(choice) {
    const root = document.documentElement;
    if (choice === "light" || choice === "dark") {
      root.setAttribute("data-theme", choice);
    } else {
      root.removeAttribute("data-theme");
    }
    document.querySelectorAll("[data-theme-choice]").forEach((btn) => {
      const active = (btn.getAttribute("data-theme-choice") || "system") === choice;
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });
    renderAllCharts();
  }

  function initThemeControls() {
    const buttons = document.querySelectorAll("[data-theme-choice]");
    if (!buttons.length) return;
    let saved = "system";
    try {
      saved = localStorage.getItem(THEME_STORAGE_KEY) || document.documentElement.getAttribute("data-theme") || "system";
    } catch (_err) {
      saved = document.documentElement.getAttribute("data-theme") || "system";
    }
    if (saved === "light" || saved === "dark") {
      applyTheme(saved);
    } else {
      applyTheme("system");
    }
    buttons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const choice = btn.getAttribute("data-theme-choice") || "system";
        try {
          if (choice === "system") localStorage.removeItem(THEME_STORAGE_KEY);
          else localStorage.setItem(THEME_STORAGE_KEY, choice);
        } catch (_err) {
          /* ignore storage restrictions */
        }
        applyTheme(choice);
      });
    });

    const mql = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)");
    if (mql && typeof mql.addEventListener === "function") {
      mql.addEventListener("change", () => renderAllCharts());
    }
    const observer = new MutationObserver((records) => {
      for (const rec of records) {
        if (rec.attributeName === "data-theme") {
          renderAllCharts();
          break;
        }
      }
    });
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  }

  function initWorkFilters() {
    const searchInput = document.getElementById("work-filter-search");
    const kindSelect = document.getElementById("work-filter-kind");
    const labelSelect = document.getElementById("work-filter-label");
    const countEl = document.getElementById("work-filter-count");
    const rows = Array.from(document.querySelectorAll("tr[data-work-item]"));
    if (!rows.length) return;

    function applyFilter() {
      const q = (searchInput ? searchInput.value : "").trim().toLowerCase();
      const kind = kindSelect ? kindSelect.value : "all";
      const label = labelSelect ? labelSelect.value : "all";
      let visible = 0;
      for (const row of rows) {
        const rowKind = row.getAttribute("data-work-kind") || "";
        const rowLabels = (row.getAttribute("data-work-labels") || "").split("|").filter(Boolean);
        const text = (row.textContent || "").toLowerCase();
        const matchKind = kind === "all" || rowKind === kind;
        const matchLabel = label === "all" || rowLabels.includes(label);
        const matchText = !q || text.includes(q);
        const show = matchKind && matchLabel && matchText;
        row.hidden = !show;
        if (show) visible += 1;
      }
      if (countEl) {
        countEl.textContent = `Showing ${visible} of ${rows.length} items`;
      }
    }

    if (searchInput) searchInput.addEventListener("input", applyFilter);
    if (kindSelect) kindSelect.addEventListener("change", applyFilter);
    if (labelSelect) labelSelect.addEventListener("change", applyFilter);
    document.querySelectorAll("[data-filter-label-pill]").forEach((pill) => {
      pill.addEventListener("click", () => {
        if (!labelSelect) return;
        const val = pill.getAttribute("data-filter-label-pill") || "all";
        labelSelect.value = labelSelect.value === val ? "all" : val;
        applyFilter();
      });
    });
    applyFilter();
  }

  function boot() {
    initThemeControls();
    renderAllCharts();
    initWorkFilters();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot, { once: true });
  } else {
    boot();
  }
})();
