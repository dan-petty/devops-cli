<script setup lang="ts">
import { componentRenderProps } from "@openuidev/vue-lang";
import type { NarrativeCardSchema } from "../schemas";

const p = defineProps(componentRenderProps);
</script>

<template>
  <div class="card mb-3">
    <div class="card-body p-4">
      <div
        v-if="p.props.title || p.props.source === 'model'"
        class="mb-2 flex flex-wrap items-center gap-2"
      >
        <h3 v-if="p.props.title" class="m-0 text-sm font-bold text-emphasis">
          {{ p.props.title }}
        </h3>
        <span v-if="p.props.source === 'model'" class="badge badge-subtle-primary">
          {{ p.props.modelName || "AI summary" }}
        </span>
      </div>
      <p class="m-0 text-sm font-normal leading-relaxed text-default">{{ p.props.text }}</p>
    </div>
  </div>
</template>
