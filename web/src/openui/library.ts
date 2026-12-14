import { createLibrary, defineComponent } from "@openuidev/vue-lang";
import AlertBanner from "./components/AlertBanner.vue";
import ChartCard from "./components/ChartCard.vue";
import KpiTile from "./components/KpiTile.vue";
import NarrativeCard from "./components/NarrativeCard.vue";
import StatusBadge from "./components/StatusBadge.vue";
import {
  AlertBannerSchema,
  ChartCardSchema,
  KpiTileSchema,
  NarrativeCardSchema,
  StatusBadgeSchema,
} from "./schemas";

export const StatusBadgeComponent = defineComponent({
  name: "StatusBadge",
  description: "Render a Hummingbird status badge (OK, Warn, Fail, Info).",
  props: StatusBadgeSchema,
  component: StatusBadge,
});

export const KpiTileComponent = defineComponent({
  name: "KpiTile",
  description: "Render a KPI metric tile card with optional delta badge and status mark.",
  props: KpiTileSchema,
  component: KpiTile,
});

export const ChartCardComponent = defineComponent({
  name: "ChartCard",
  description: "Render an interactive Chart.js visualization inside a Hummingbird card with accessible table.",
  props: ChartCardSchema,
  component: ChartCard,
});

export const AlertBannerComponent = defineComponent({
  name: "AlertBanner",
  description: "Render a Hummingbird alert banner (info, success, warning, danger).",
  props: AlertBannerSchema,
  component: AlertBanner,
});

export const NarrativeCardComponent = defineComponent({
  name: "NarrativeCard",
  description: "Render a narrative or executive summary card with optional model provenance badge.",
  props: NarrativeCardSchema,
  component: NarrativeCard,
});

export const devopsUiLibrary = createLibrary({
  components: [
    StatusBadgeComponent,
    KpiTileComponent,
    ChartCardComponent,
    AlertBannerComponent,
    NarrativeCardComponent,
  ],
  root: "NarrativeCard",
});

export function buildOpenUiSystemPrompt(): string {
  return devopsUiLibrary.prompt({
    preamble:
      "Render engineering review summaries and dashboards using the DevOps CLI Vue + Hummingbird OpenUI component library.",
    examples: [
      'root = NarrativeCard(title="Executive summary", source="model", text="Reliability remained steady.")',
    ],
  });
}
