<script setup lang="ts">
import { applyTheme, currentTheme, type ThemeChoice } from "../theme";

const choices: Array<{ id: ThemeChoice; label: string }> = [
  { id: "system", label: "System" },
  { id: "light", label: "Light" },
  { id: "dark", label: "Dark" },
];
</script>

<template>
  <div class="btn-group btn-group-sm" role="group" aria-label="Color theme">
    <button
      v-for="item in choices"
      :key="item.id"
      type="button"
      class="btn"
      :class="currentTheme === item.id ? 'btn-primary' : 'btn-outline-secondary'"
      :data-theme-choice="item.id"
      :aria-pressed="currentTheme === item.id ? 'true' : 'false'"
      @click="applyTheme(item.id)"
    >
      {{ item.label }}
    </button>
  </div>
</template>
