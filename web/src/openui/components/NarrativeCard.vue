<script setup lang="ts">
import { componentRenderProps } from "@openuidev/vue-lang";
import type { NarrativeCardSchema } from "../schemas";

const p = defineProps(componentRenderProps<typeof NarrativeCardSchema>());
</script>

<template>
  <div class="card mb-3">
    <div class="card-body p-4">
      <div v-if="p.props.title || p.props.source" class="mb-2 flex flex-wrap items-center gap-2">
        <h3 v-if="p.props.title" class="m-0 text-sm font-semibold text-emphasis">
          {{ p.props.title }}
        </h3>
        <span
          v-if="p.props.source"
          :class="
            p.props.source === 'model' ? 'badge badge-subtle-primary' : 'badge badge-subtle-secondary'
          "
        >
          {{ p.props.source === "model" && p.props.modelName ? `model (${p.props.modelName})` : p.props.source }}
        </span>
      </div>
      <p class="m-0 text-sm leading-relaxed text-default">{{ p.props.text }}</p>
    </div>
  </div>
</template>
