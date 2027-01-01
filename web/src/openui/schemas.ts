import { z } from "zod/v4";

const StatusMarkSchema = z.enum(["OK", "Warn", "Fail", "Info", "Not known"]);

export const StatusBadgeSchema = z.object({
  mark: StatusMarkSchema.default("Info"),
  label: z.string(),
});

export const KpiTileSchema = z.object({
  label: z.string(),
  value: z.string(),
  sub: z.string().optional(),
  deltaText: z.string().optional(),
  deltaTone: z.enum(["ok", "warn", "fail", "neutral"]).optional(),
  mark: StatusMarkSchema.optional(),
  href: z.string().optional(),
});

export const ChartDatasetSchema = z.object({
  label: z.string(),
  data: z.array(z.number().nullable()),
  color: z.string().optional(),
  colors: z.array(z.string()).optional(),
  fill: z.boolean().optional(),
  dash: z.array(z.number()).optional(),
});

export const ChartReferenceLineSchema = z.object({
  axis: z.enum(["x", "y"]).default("y"),
  value: z.number(),
  label: z.string().optional(),
  color: z.string().optional(),
});

export const ChartCardSchema = z.object({
  id: z.string(),
  kind: z.enum(["bar", "horizontal-bar", "stacked-horizontal", "line", "doughnut"]).default("bar"),
  title: z.string(),
  caption: z.string().optional(),
  unit: z.string().optional(),
  valueTitle: z.string().optional(),
  suggestedMax: z.number().optional(),
  labels: z.array(z.string()),
  datasets: z.array(ChartDatasetSchema),
  referenceLines: z.array(ChartReferenceLineSchema).optional(),
  columns: z.array(z.string()).optional(),
  rows: z.array(z.array(z.string())).optional(),
  tableSummary: z.string().optional(),
});

export const AlertBannerSchema = z.object({
  tone: z.enum(["info", "success", "warning", "danger"]).default("info"),
  title: z.string().optional(),
  message: z.string(),
});

export const NarrativeCardSchema = z.object({
  title: z.string().optional(),
  source: z.string().optional(),
  modelName: z.string().optional(),
  text: z.string(),
});

export type StatusBadgeProps = z.infer<typeof StatusBadgeSchema>;
export type KpiTileProps = z.infer<typeof KpiTileSchema>;
export type ChartCardProps = z.infer<typeof ChartCardSchema>;
export type AlertBannerProps = z.infer<typeof AlertBannerSchema>;
export type NarrativeCardProps = z.infer<typeof NarrativeCardSchema>;
