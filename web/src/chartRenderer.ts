import { resolveChartPalette, type ChartPalette } from "./theme";

export interface ChartDatasetSpec {
  label: string;
  data: Array<number | null>;
  color?: string;
  colors?: string[];
  fill?: boolean;
  dash?: number[];
}

export interface ChartReferenceLineSpec {
  axis?: "x" | "y";
  value: number;
  label?: string;
  color?: string;
}

export interface ChartSpec {
  id: string;
  kind?: "bar" | "horizontal-bar" | "stacked-horizontal" | "line" | "doughnut" | "dot-interval";
  title?: string;
  caption?: string;
  unit?: string;
  valueTitle?: string;
  suggestedMax?: number;
  beginAtZero?: boolean;
  labels: string[];
  datasets: ChartDatasetSpec[];
  referenceLines?: ChartReferenceLineSpec[];
  // The [low, high] of each label of a dot chart.
  intervals?: Array<[number, number]>;
}

declare global {
  interface Window {
    Chart?: any;
  }
}

const SERIES_KEYS = ["cat1", "cat2", "cat3"];

function pickColor(palette: ChartPalette, key: string): string {
  return palette.colors[key] || palette.colors.accent;
}

// The color of a series that names none (DESIGN.md C7): a single series has the text color, and a
// chart has 3 colored series at most, then "Other".
function seriesKey(idx: number, count: number): string {
  return count === 1 ? "fg" : SERIES_KEYS[idx] || "neutral";
}

function withAlpha(color: string, alpha: number): string {
  if (!color) return `rgba(59, 130, 246, ${alpha})`;
  if (color.startsWith("#") && (color.length === 7 || color.length === 4)) {
    let hex = color.slice(1);
    if (hex.length === 3) {
      hex = hex
        .split("")
        .map((c) => c + c)
        .join("");
    }
    const r = Number.parseInt(hex.slice(0, 2), 16);
    const g = Number.parseInt(hex.slice(2, 4), 16);
    const b = Number.parseInt(hex.slice(4, 6), 16);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }
  const match = color.match(/^rgb\((\d+),\s*(\d+),\s*(\d+)\)$/);
  if (match) {
    return `rgba(${match[1]}, ${match[2]}, ${match[3]}, ${alpha})`;
  }
  return color;
}

export function formatChartValue(value: number | null | undefined, unit?: string): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "-";
  if (unit === "%") return `${Number(value).toFixed(1)}%`;
  if (unit === "ratio") return `${(Number(value) * 100).toFixed(1)}%`;
  if (unit === "USD") return `$${Number(value).toFixed(2)}`;
  if (unit === "bytes") {
    const abs = Math.abs(value);
    if (abs >= 1024 ** 3) return `${(value / 1024 ** 3).toFixed(2)} GiB`;
    if (abs >= 1024 ** 2) return `${(value / 1024 ** 2).toFixed(1)} MiB`;
    if (abs >= 1024) return `${(value / 1024).toFixed(1)} KiB`;
    return `${Math.round(value)} B`;
  }
  if (unit === "s") {
    if (value < 60) return `${Math.round(value)} s`;
    if (value < 3600) {
      const m = Math.floor(value / 60);
      const s = Math.round(value % 60);
      return `${m}m ${String(s).padStart(2, "0")}s`;
    }
    return `${(value / 3600).toFixed(1)} h`;
  }
  if (unit === "pp") return `${value >= 0 ? "+" : ""}${Number(value).toFixed(1)} pp`;
  return unit ? `${Number(value).toLocaleString()} ${unit}` : Number(value).toLocaleString();
}

function drawPillLabel(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  stroke: string,
  surface: string,
): void {
  const padX = 5;
  const height = 16;
  const textW = ctx.measureText(text).width;
  const boxW = textW + padX * 2;
  ctx.save();
  ctx.fillStyle = surface;
  ctx.strokeStyle = withAlpha(stroke, 0.45);
  ctx.lineWidth = 0.75;
  ctx.beginPath();
  const radius = 2;
  ctx.roundRect(x, y, boxW, height, radius);
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = stroke;
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  ctx.fillText(text, x + padX, y + height / 2 + 0.5);
  ctx.restore();
}

function referenceLinesPlugin(palette: ChartPalette) {
  return {
    id: "devopsReferenceLines",
    afterDatasetsDraw(chart: any) {
      const refs: ChartReferenceLineSpec[] =
        chart.options?.plugins?.devopsReferenceLines?.lines || [];
      if (!refs.length) return;
      const { ctx, chartArea, scales, width } = chart;
      if (!chartArea) return;
      ctx.save();
      ctx.font = `600 11px ${palette.sans}`;

      // Track horizontal pill extents per top-gutter lane so vertical threshold labels never overlap.
      const laneRightEdges: number[] = [];

      const xRefs = refs
        .filter((r) => r.axis === "x")
        .map((r) => ({ ref: r, px: scales.x?.getPixelForValue(r.value) }))
        .filter((entry) => Number.isFinite(entry.px))
        .sort((a, b) => a.px - b.px);

      for (const { ref, px } of xRefs) {
        if (px < chartArea.left - 1 || px > chartArea.right + 1) continue;
        const stroke = pickColor(palette, ref.color || "muted");
        ctx.strokeStyle = stroke;
        ctx.lineWidth = 1.5;
        ctx.setLineDash([5, 4]);
        ctx.beginPath();
        ctx.moveTo(px, chartArea.top);
        ctx.lineTo(px, chartArea.bottom);
        ctx.stroke();
        ctx.setLineDash([]);

        if (ref.label) {
          const boxW = ctx.measureText(ref.label).width + 10;
          const desiredX = Math.max(chartArea.left, Math.min(width - boxW - 4, px - boxW / 2));
          let lane = 0;
          while (lane < laneRightEdges.length && desiredX < laneRightEdges[lane] + 6) {
            lane += 1;
          }
          const pillY = Math.max(2, chartArea.top - 22 - lane * 20);
          laneRightEdges[lane] = desiredX + boxW;

          // Draw a short vertical tick connecting the pill to the dashed line.
          ctx.strokeStyle = stroke;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(px, pillY + 16);
          ctx.lineTo(px, chartArea.top);
          ctx.stroke();

          drawPillLabel(ctx, ref.label, desiredX, pillY, stroke, palette.surface);
        }
      }

      for (const ref of refs) {
        if (ref.axis === "x") continue;
        const scale = scales.y;
        if (!scale) continue;
        const px = scale.getPixelForValue(ref.value);
        if (!Number.isFinite(px) || px < chartArea.top || px > chartArea.bottom) continue;
        const stroke = pickColor(palette, ref.color || "muted");
        ctx.strokeStyle = stroke;
        ctx.lineWidth = 1.5;
        ctx.setLineDash([5, 4]);
        ctx.beginPath();
        ctx.moveTo(chartArea.left, px);
        ctx.lineTo(chartArea.right, px);
        ctx.stroke();
        ctx.setLineDash([]);
        if (ref.label) {
          const boxW = ctx.measureText(ref.label).width + 10;
          const pillX = Math.max(chartArea.left + 4, chartArea.right - boxW - 4);
          const pillY = Math.max(chartArea.top + 2, px - 19);
          drawPillLabel(ctx, ref.label, pillX, pillY, stroke, palette.surface);
        }
      }
      ctx.restore();
    },
  };
}

function barValueLabelsPlugin(palette: ChartPalette, unit?: string) {
  return {
    id: "devopsBarValueLabels",
    afterDatasetsDraw(chart: any) {
      if (chart.config?.type !== "bar") return;
      const datasets = chart.data?.datasets || [];
      if (datasets.length !== 1) return;
      const meta = chart.getDatasetMeta(0);
      if (!meta?.data?.length) return;
      const isHorizontal = chart.options?.indexAxis === "y";
      const { ctx, chartArea } = chart;
      if (!chartArea) return;
      ctx.save();
      ctx.font = `600 11px ${palette.sans}`;
      ctx.fillStyle = palette.fg;
      // The halo of a label (DESIGN.md C8) keeps it readable on a bar, which has the same color.
      ctx.strokeStyle = palette.bg;
      ctx.lineWidth = 3;
      ctx.lineJoin = "round";
      const drawLabel = (text: string, x: number, y: number) => {
        ctx.strokeText(text, x, y);
        ctx.fillText(text, x, y);
      };
      const values = datasets[0].data || [];
      for (let i = 0; i < meta.data.length; i += 1) {
        const raw = values[i];
        if (typeof raw !== "number" || Number.isNaN(raw)) continue;
        const text = formatChartValue(raw, unit);
        const bar = meta.data[i];
        if (isHorizontal) {
          const textW = ctx.measureText(text).width;
          const x = Math.min(chart.width - textW - 2, bar.x + 6);
          ctx.textAlign = "left";
          ctx.textBaseline = "middle";
          drawLabel(text, x, bar.y);
        } else {
          ctx.textAlign = "center";
          ctx.textBaseline = "bottom";
          drawLabel(text, bar.x, Math.max(chartArea.top + 12, bar.y - 4));
        }
      }
      ctx.restore();
    },
  };
}

// A chart with 2 or more lines names each line where it ends (DESIGN.md C7), so the neutral series
// reads without its color. The title and the axis name a single line. The labels keep the order of
// the lines and have the text color, and a label moves only as far as the one beside it needs.
function lineEndLabelsPlugin(palette: ChartPalette) {
  return {
    id: "devopsLineEndLabels",
    afterDatasetsDraw(chart: any) {
      if (chart.config?.type !== "line" || chart.data.datasets.length < 2) return;
      const { ctx, chartArea } = chart;
      if (!chartArea) return;
      const lineHeight = 13;
      const margin = 6;
      const labels: { text: string; x: number; y: number }[] = [];
      for (const meta of chart.getSortedVisibleDatasetMetas()) {
        const dataset = chart.data.datasets[meta.index];
        const values = dataset.data || [];
        let last = values.length - 1;
        while (last >= 0 && (values[last] === null || values[last] === undefined)) last -= 1;
        const point = meta.data?.[last];
        if (!dataset.label || !point) continue;
        labels.push({ text: dataset.label, x: point.x + margin, y: point.y });
      }
      labels.sort((a, b) => a.y - b.y);
      let limit = chartArea.top + margin;
      for (const label of labels) {
        label.y = Math.max(label.y, limit);
        limit = label.y + lineHeight;
      }
      limit = chartArea.bottom - margin;
      for (const label of labels.reverse()) {
        label.y = Math.min(label.y, limit);
        limit = label.y - lineHeight;
      }
      ctx.save();
      ctx.font = `600 11px ${palette.sans}`;
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      // The halo of a label (DESIGN.md C8) keeps it readable on a line of another series.
      ctx.lineWidth = 3;
      ctx.lineJoin = "round";
      ctx.strokeStyle = palette.bg;
      ctx.fillStyle = palette.fg;
      for (const label of labels) {
        ctx.strokeText(label.text, label.x, label.y);
        ctx.fillText(label.text, label.x, label.y);
      }
      ctx.restore();
    },
  };
}

// A dot chart is a horizontal bar chart, so the names have their axis. Each point is in a line
// dataset with no line, and its interval is a floating bar of 2 px behind the point (DESIGN.md C10).
function dotIntervalDatasets(spec: ChartSpec, color: string): any[] {
  const points = spec.datasets.map((ds) => ({
    type: "line",
    label: ds.label,
    data: ds.data,
    showLine: false,
    borderColor: color,
    backgroundColor: color,
    pointRadius: 4.5,
    pointHoverRadius: 6,
  }));
  return [
    ...points,
    { label: "95% interval", data: spec.intervals, backgroundColor: color, barThickness: 2 },
  ];
}

export function renderChartCanvas(canvas: HTMLCanvasElement, spec: ChartSpec): any | null {
  const ChartCtor = window.Chart;
  if (!ChartCtor) return null;

  const palette = resolveChartPalette();
  const isStacked = spec.kind === "stacked-horizontal";
  const isDotInterval = spec.kind === "dot-interval";
  const isHorizontal = spec.kind === "horizontal-bar" || isStacked || isDotInterval;
  const isDoughnut = spec.kind === "doughnut";
  const isLine = spec.kind === "line";
  const chartType = isHorizontal ? "bar" : spec.kind || "bar";

  const seriesDataset = (ds: ChartDatasetSpec, idx: number, all: ChartDatasetSpec[]) => {
    const baseColor = pickColor(palette, ds.color || seriesKey(idx, all.length));
    if (isDoughnut) {
      const sliceColors = (ds.data || []).map((_, sIdx, slices) =>
        pickColor(palette, ds.colors?.[sIdx] || seriesKey(sIdx, slices.length)),
      );
      return {
        label: ds.label,
        data: ds.data,
        backgroundColor: sliceColors,
        borderColor: palette.surface,
        borderWidth: 2,
      };
    }
    if (isLine) {
      return {
        label: ds.label,
        data: ds.data,
        borderColor: baseColor,
        backgroundColor: ds.fill ? withAlpha(baseColor, 0.16) : baseColor,
        fill: Boolean(ds.fill),
        tension: 0.25,
        pointRadius: 3.5,
        pointHoverRadius: 5,
        borderWidth: 2,
        borderDash: ds.dash ?? [],
      };
    }
    const barColors = ds.colors ? ds.colors.map((c) => pickColor(palette, c)) : baseColor;
    return {
      label: ds.label,
      data: ds.data,
      backgroundColor: barColors,
      borderRadius: 2,
      maxBarThickness: 28,
    };
  };
  const datasets = isDotInterval
    ? dotIntervalDatasets(spec, pickColor(palette, "fg"))
    : (spec.datasets || []).map(seriesDataset);

  const valueAxis = isHorizontal ? "x" : "y";
  const catAxis = isHorizontal ? "y" : "x";
  const scales = isDoughnut
    ? {}
    : {
        [catAxis]: {
          stacked: isStacked,
          ticks: {
            color: palette.muted,
            font: { family: palette.sans, size: 12 },
            autoSkip: !isHorizontal,
            maxRotation: isHorizontal ? 0 : 40,
          },
          grid: { display: false },
          border: { color: palette.grid },
        },
        [valueAxis]: {
          stacked: isStacked,
          beginAtZero: spec.beginAtZero !== false,
          suggestedMax: spec.suggestedMax,
          title: spec.valueTitle
            ? {
                display: true,
                text: spec.valueTitle,
                color: palette.muted,
                font: { family: palette.sans, size: 12, weight: "600" },
              }
            : { display: false },
          ticks: {
            color: palette.muted,
            font: { family: palette.sans, size: 12 },
            callback: (val: number) => formatChartValue(val, spec.unit),
          },
          grid: { color: palette.grid },
          border: { color: palette.grid },
        },
      };

  const xRefCount = (spec.referenceLines || []).filter((r) => r.axis === "x" && r.label).length;
  const topPad = xRefCount >= 2 ? 46 : xRefCount === 1 ? 26 : 14;
  // The end labels of 2 or more lines need their room to the right of the last point.
  const hasEndLabels = isLine && datasets.length > 1;
  let endLabelPad = 0;
  if (hasEndLabels) {
    const measureCtx = canvas.getContext("2d");
    if (measureCtx) {
      measureCtx.save();
      measureCtx.font = `600 11px ${palette.sans}`;
      endLabelPad = Math.max(
        0,
        ...(spec.datasets || []).map((ds) => measureCtx.measureText(ds.label || "").width),
      );
      measureCtx.restore();
    }
  }
  const rightPad =
    isHorizontal && datasets.length === 1 ? 56 : hasEndLabels ? endLabelPad + 12 : 8;

  return new ChartCtor(canvas.getContext("2d"), {
    type: chartType,
    data: { labels: spec.labels || [], datasets },
    plugins: [
      referenceLinesPlugin(palette),
      barValueLabelsPlugin(palette, spec.unit),
      lineEndLabelsPlugin(palette),
    ],
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      layout: { padding: { top: topPad, right: rightPad } },
      indexAxis: isHorizontal ? "y" : "x",
      // Without an axis, Chart.js takes the row with the nearest value, not the row of the pointer.
      interaction: { mode: "index", axis: catAxis, intersect: false },
      plugins: {
        legend: {
          display: isDoughnut || (datasets.length > 1 && !isDotInterval),
          position: "top",
          labels: {
            color: palette.fg,
            font: { family: palette.sans, size: 12 },
            boxWidth: 12,
            padding: 12,
            // A line chart shows a line swatch with the dash of the series (DESIGN.md C7).
            usePointStyle: isLine,
            pointStyle: isLine ? "line" : undefined,
          },
        },
        tooltip: {
          backgroundColor: palette.surface,
          titleColor: palette.fg,
          bodyColor: palette.fg,
          borderColor: palette.border,
          borderWidth: 1,
          padding: 10,
          callbacks: {
            label: (ctx: any) => {
              const raw = isHorizontal ? ctx.parsed?.x : isDoughnut ? ctx.parsed : ctx.parsed?.y;
              const prefix = ctx.dataset?.label ? `${ctx.dataset.label}: ` : "";
              if (Array.isArray(ctx.raw)) {
                return `${prefix}${ctx.raw.map((v: number) => formatChartValue(v, spec.unit)).join(" to ")}`;
              }
              return `${prefix}${formatChartValue(raw, spec.unit)}`;
            },
          },
        },
        devopsReferenceLines: { lines: spec.referenceLines || [] },
      },
      scales,
    },
  });
}
