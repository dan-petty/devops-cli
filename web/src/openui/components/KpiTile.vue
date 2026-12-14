<script setup lang="ts">
import { computed } from "vue";
import { componentRenderProps } from "@openuidev/vue-lang";
import type { KpiTileSchema } from "../schemas";

const p = defineProps(componentRenderProps<typeof KpiTileSchema>());

const deltaClass = computed(() => {
  const tone = p.props.deltaTone || "neutral";
  if (tone === "ok") return "badge badge-subtle-success";
  if (tone === "warn") return "badge badge-subtle-warning";
  if (tone === "fail") return "badge badge-subtle-danger";
  return "badge badge-subtle-secondary";
});

const markClass = computed(() => {
  const mark = p.props.mark;
  if (mark === "OK") return "badge badge-subtle-success";
  if (mark === "Warn") return "badge badge-subtle-warning";
  if (mark === "Fail") return "badge badge-subtle-danger";
  if (mark === "Info") return "badge badge-subtle-info";
  return "";
});
</script>

<template>
  <component
    :is="p.props.href ? 'a' : 'div'"
    :href="p.props.href"
    class="card h-full no-underline transition hover:border-primary"
  >
    <div class="card-body flex flex-col gap-1.5 p-4">
      <div class="flex items-center justify-between gap-2">
        <span class="text-xs font-semibold uppercase tracking-wide text-muted">{{ p.props.label }}</span>
        <span v-if="p.props.mark" :class="markClass">{{ p.props.mark }}</span>
      </div>
      <div class="text-2xl font-semibold tracking-tight tabular-nums text-emphasis">
        {{ p.props.value }}
      </div>
      <div v-if="p.props.deltaText" class="mt-0.5">
        <span :class="deltaClass">{{ p.props.deltaText }}</span>
      </div>
      <div v-if="p.props.sub" class="text-xs text-muted">{{ p.props.sub }}</div>
    </div>
  </component>
</template>
