<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";

interface SearchEntry {
  title: string;
  section: string;
  href: string;
  excerpt: string;
}

const props = defineProps<{
  indexUrl: string;
  rootPrefix: string;
}>();

const query = ref("");
const entries = ref<SearchEntry[]>([]);
const loaded = ref(false);
const open = ref(false);
const inputEl = ref<HTMLInputElement | null>(null);

async function ensureLoaded(): Promise<void> {
  if (loaded.value) return;
  loaded.value = true;
  try {
    const resp = await fetch(props.indexUrl);
    if (!resp.ok) return;
    const raw = (await resp.json()) as SearchEntry[];
    if (Array.isArray(raw)) entries.value = raw;
  } catch {
    // Offline file:// fallback simply leaves search empty without throwing.
  }
}

const matches = computed(() => {
  const q = query.value.trim().toLowerCase();
  if (!q) return [];
  return entries.value
    .filter(
      (item) =>
        item.title.toLowerCase().includes(q) ||
        item.section.toLowerCase().includes(q) ||
        item.excerpt.toLowerCase().includes(q),
    )
    .slice(0, 8);
});

function resolveHref(rel: string): string {
  if (!rel || rel === ".") return props.rootPrefix || "./";
  return `${props.rootPrefix}${rel}`;
}

function onKeyDown(e: KeyboardEvent): void {
  if (e.key === "/" && document.activeElement !== inputEl.value) {
    e.preventDefault();
    inputEl.value?.focus();
  } else if (e.key === "Escape") {
    open.value = false;
    inputEl.value?.blur();
  }
}

onMounted(() => window.addEventListener("keydown", onKeyDown));
onUnmounted(() => window.removeEventListener("keydown", onKeyDown));
</script>

<template>
  <div class="relative w-full sm:w-64">
    <input
      ref="inputEl"
      v-model="query"
      type="search"
      class="form-control form-control-sm w-full"
      placeholder="Search docs (press /)…"
      aria-label="Search documentation"
      @focus="
        open = true;
        ensureLoaded();
      "
      @input="
        open = true;
        ensureLoaded();
      "
    />
    <div
      v-if="open && query.trim()"
      class="card absolute right-0 left-0 z-30 mt-1 max-h-80 overflow-y-auto shadow-lg"
      role="listbox"
      aria-label="Search results"
    >
      <div v-if="matches.length" class="divide-y divide-subtle">
        <a
          v-for="item in matches"
          :key="item.href"
          :href="resolveHref(item.href)"
          class="block px-3 py-2 text-sm no-underline hover:bg-subtle"
        >
          <div class="font-bold text-emphasis">{{ item.title }}</div>
          <div class="text-xs text-muted">{{ item.section }}</div>
          <div v-if="item.excerpt" class="mt-0.5 line-clamp-2 text-xs text-muted">
            {{ item.excerpt }}
          </div>
        </a>
      </div>
      <p v-else class="m-0 px-3 py-2 text-xs text-muted">No matching pages.</p>
    </div>
  </div>
</template>
