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

const effectiveSpecs = computed<string[]>(() => {
  if (props.openuiLang && props.openuiLang.trim()) {
    return [props.openuiLang];
  }
  if (props.narratives && props.narratives.length > 0) {
    const kindTitles: Record<string, string> = {
      incident: "Reliability summary",
      functional_change: "Functional changes",
      lead: "Overview",
    };
    return props.narratives
      .filter((item) => item && item.text && item.text.trim())
      .map((item) => {
        const rawKind = item.kind.replace(/_/g, " ");
        const title = kindTitles[item.kind] || rawKind.charAt(0).toUpperCase() + rawKind.slice(1);
        const modelArg = item.model_name ? quote(item.model_name) : "null";
        return `root = NarrativeCard(${quote(title)}, ${quote(item.source || "summary")}, ${modelArg}, ${quote(item.text)})`;
      });
  }
  if (props.summaryText) {
    return [`root = NarrativeCard("Executive summary", "summary", null, ${quote(props.summaryText)})`];
  }
  return [];
});
</script>

<template>
  <div v-if="effectiveSpecs.length" class="openui-rendered-slot space-y-3">
    <Renderer
      v-for="(spec, idx) in effectiveSpecs"
      :key="idx"
      :response="spec"
      :library="devopsUiLibrary"
      :is-streaming="false"
    />
  </div>
</template>
