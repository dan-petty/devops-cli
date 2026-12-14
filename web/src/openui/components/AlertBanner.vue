<script setup lang="ts">
import { computed } from "vue";
import { componentRenderProps } from "@openuidev/vue-lang";
import type { AlertBannerSchema } from "../schemas";

const p = defineProps(componentRenderProps<typeof AlertBannerSchema>());

const alertClass = computed(() => {
  const tone = p.props.tone || "info";
  if (tone === "success") return "alert alert-subtle-success";
  if (tone === "warning") return "alert alert-subtle-warning";
  if (tone === "danger") return "alert alert-subtle-danger";
  return "alert alert-subtle-info";
});
</script>

<template>
  <div :class="alertClass" role="alert">
    <strong v-if="p.props.title" class="mr-1.5">{{ p.props.title }}</strong>
    <span>{{ p.props.message }}</span>
  </div>
</template>
