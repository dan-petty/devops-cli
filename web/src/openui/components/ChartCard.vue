<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import { componentRenderProps } from "@openuidev/vue-lang";
import { renderChartCanvas } from "../../chartRenderer";
import { themeRevision } from "../../theme";
import type { ChartCardSchema } from "../schemas";

const p = defineProps(componentRenderProps<typeof ChartCardSchema>());
const canvasEl = ref<HTMLCanvasElement | null>(null);
const hasChart = ref(true);
let instance: any = null;

function mountChart() {
  if (instance) {
    instance.destroy();
    instance = null;
  }
  if (!canvasEl.value) return;
  instance = renderChartCanvas(canvasEl.value, p.props);
  hasChart.value = Boolean(instance);
}

onMounted(mountChart);
watch([() => p.props, themeRevision], mountChart, { deep: true });
onBeforeUnmount(() => {
  if (instance) {
    instance.destroy();
    instance = null;
  }
});
</script>

<template>
  <figure class="card mb-4">
    <div class="card-body p-4">
      <div class="mb-2 flex items-start justify-between gap-2">
        <h4 class="m-0 text-sm font-semibold text-emphasis">{{ p.props.title }}</h4>
      </div>
      <div
        class="chart-canvas-wrap"
        :class="{ 'chart-canvas-wrap--tall': p.props.kind === 'horizontal-bar' }"
        :style="
          p.props.kind === 'horizontal-bar'
            ? { height: `${Math.max(220, Math.min(440, (p.props.labels?.length || 1) * 32 + 64))}px` }
            : { height: '260px' }
        "
      >
        <canvas
          ref="canvasEl"
          :data-chart-id="p.props.id"
          role="img"
          :aria-label="p.props.title"
        ></canvas>
      </div>
      <p v-if="!hasChart" class="mt-2 text-xs text-muted">
        Interactive chart requires Chart.js; exact values appear in the table below.
      </p>
      <figcaption v-if="p.props.caption" class="mt-2 text-xs text-muted">
        {{ p.props.caption }}
      </figcaption>
      <details v-if="p.props.rows && p.props.rows.length" class="figure-table mt-3">
        <summary class="text-xs font-medium text-muted">
          {{ p.props.tableSummary || `Table data (${p.props.rows.length} rows)` }}
        </summary>
        <div class="table-scroll mt-2">
          <table class="table table-sm mb-0 text-xs">
            <thead v-if="p.props.columns && p.props.columns.length">
              <tr>
                <th v-for="col in p.props.columns" :key="col">{{ col }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, rIdx) in p.props.rows" :key="rIdx">
                <td v-for="(cell, cIdx) in row" :key="cIdx" class="tabular-nums">{{ cell }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </details>
    </div>
  </figure>
</template>
