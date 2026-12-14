<script setup lang="ts">
import { computed } from "vue";
import { Renderer } from "@openuidev/vue-lang";
import { devopsUiLibrary } from "../openui/library";

interface NarrativeItem {
  kind: string;
  source: string;
  model_name?: string | null;
  text: string;
}

const props = defineProps<{
  openuiLang?: string;
  narratives?: NarrativeItem[];
  summaryText?: string;
}>();

function quote(value: string): string {
  return JSON.stringify(value);
}

const effectiveSpec = computed(() => {
  if (props.openuiLang && props.openuiLang.trim()) {
    return props.openuiLang;
  }
  if (props.narratives && props.narratives.length > 0) {
    const first = props.narratives[0];
    const title = first.kind.replace(/_/g, " ");
    const modelPart = first.model_name ? `, modelName=${quote(first.model_name)}` : "";
    return `root = NarrativeCard(title=${quote(title)}, source=${quote(first.source)}${modelPart}, text=${quote(first.text)})`;
  }
  if (props.summaryText) {
    return `root = NarrativeCard(title="Executive summary", source="summary", text=${quote(props.summaryText)})`;
  }
  return "";
});
</script>

<template>
  <div v-if="effectiveSpec" class="openui-rendered-slot">
    <Renderer :response="effectiveSpec" :library="devopsUiLibrary" :is-streaming="false" />
  </div>
</template>
