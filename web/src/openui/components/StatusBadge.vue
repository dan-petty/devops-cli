<script setup lang="ts">
import { computed } from "vue";
import { componentRenderProps } from "@openuidev/vue-lang";
import type { StatusBadgeSchema } from "../schemas";

const p = defineProps(componentRenderProps<typeof StatusBadgeSchema>());

const badgeClass = computed(() => {
  const mark = p.props.mark || "Info";
  if (mark === "OK") return "badge badge-subtle-success";
  if (mark === "Warn") return "badge badge-subtle-warning";
  if (mark === "Fail") return "badge badge-subtle-danger";
  return "badge badge-subtle-info";
});
</script>

<template>
  <span :class="badgeClass">{{ p.props.label }}</span>
</template>
