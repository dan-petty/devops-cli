<script setup lang="ts">
import { computed, ref } from "vue";
import ThemeSwitcher from "./ThemeSwitcher.vue";

interface BreadcrumbItem {
  label: string;
  href?: string;
}

interface BucketKindCard {
  kind: string;
  title: string;
  description: string;
  href: string;
  object_count: number;
}

interface RepoDirectoryCard {
  repo: string;
  latest_id: string;
  latest_href: string;
  repo_index_href: string;
  window_count: number;
}

interface WindowEntryRow {
  id: string;
  kind: string;
  period: string;
  report_href: string;
  summary_href: string;
  data_href: string;
}

interface RawObjectRow {
  name: string;
  href: string;
  size: string;
  sha256: string;
}

export interface StoreIndexPayload {
  view: "bucket" | "project-review-kind" | "raw-kind" | "repo-windows";
  title: string;
  subtitle: string;
  breadcrumbs: BreadcrumbItem[];
  kinds?: BucketKindCard[];
  repos?: RepoDirectoryCard[];
  windows?: WindowEntryRow[];
  objects?: RawObjectRow[];
  json_href?: string;
}

const props = defineProps<{ payload: StoreIndexPayload }>();
const search = ref("");
const norm = computed(() => search.value.trim().toLowerCase());

const filteredRepos = computed(() => {
  const list = props.payload.repos || [];
  if (!norm.value) return list;
  return list.filter(
    (r) => r.repo.toLowerCase().includes(norm.value) || r.latest_id.toLowerCase().includes(norm.value),
  );
});

const filteredWindows = computed(() => {
  const list = props.payload.windows || [];
  if (!norm.value) return list;
  return list.filter(
    (w) =>
      w.id.toLowerCase().includes(norm.value) ||
      w.kind.toLowerCase().includes(norm.value) ||
      w.period.toLowerCase().includes(norm.value),
  );
});

const filteredObjects = computed(() => {
  const list = props.payload.objects || [];
  if (!norm.value) return list;
  return list.filter((o) => o.name.toLowerCase().includes(norm.value));
});
</script>

<template>
  <main class="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:px-8">
    <header class="mb-6 flex flex-wrap items-center justify-between gap-3 border-b border-subtle pb-4">
      <nav aria-label="Breadcrumb">
        <ol class="breadcrumb mb-0">
          <li
            v-for="(crumb, idx) in props.payload.breadcrumbs"
            :key="idx"
            class="breadcrumb-item"
            :class="{ active: !crumb.href }"
          >
            <a v-if="crumb.href" :href="crumb.href">{{ crumb.label }}</a>
            <span v-else aria-current="page">{{ crumb.label }}</span>
          </li>
        </ol>
      </nav>
      <ThemeSwitcher />
    </header>

    <div class="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="mb-1 text-3xl font-bold tracking-tight text-emphasis">
          {{ props.payload.title }}
        </h1>
        <p class="m-0 text-sm font-normal text-muted">{{ props.payload.subtitle }}</p>
      </div>
      <div
        v-if="props.payload.view !== 'bucket'"
        class="w-full sm:w-64"
      >
        <input
          v-model="search"
          type="search"
          class="form-control form-control-sm"
          placeholder="Search..."
          aria-label="Filter directory entries"
        />
      </div>
    </div>

    <div
      v-if="props.payload.view === 'bucket'"
      class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3"
    >
      <a
        v-for="item in props.payload.kinds || []"
        :key="item.kind"
        :href="item.href"
        class="card no-underline transition hover:border-primary"
      >
        <div class="card-body flex flex-col gap-2 p-5">
          <div class="flex items-center justify-between gap-2">
            <h2 class="m-0 text-lg font-bold text-emphasis">{{ item.title }}</h2>
            <span class="badge badge-subtle-primary tabular-nums">{{ item.object_count }}</span>
          </div>
          <p class="m-0 text-sm font-normal text-muted">{{ item.description }}</p>
        </div>
      </a>
      <p
        v-if="!(props.payload.kinds && props.payload.kinds.length)"
        class="text-sm text-muted"
      >
        No reports have been published to this bucket yet.
      </p>
    </div>

    <div
      v-else-if="props.payload.view === 'project-review-kind'"
      class="grid grid-cols-1 gap-4 md:grid-cols-2"
    >
      <div
        v-for="repo in filteredRepos"
        :key="repo.repo"
        class="card"
      >
        <div class="card-body flex flex-col gap-3 p-5">
          <div class="flex items-center justify-between gap-2">
            <h2 class="m-0 text-lg font-bold text-emphasis">{{ repo.repo }}</h2>
            <span class="badge badge-subtle-secondary tabular-nums">
              {{ repo.window_count }} {{ repo.window_count === 1 ? "window" : "windows" }}
            </span>
          </div>
          <div class="flex flex-wrap items-center gap-2">
            <a :href="repo.latest_href" class="btn btn-sm btn-primary">
              Latest: {{ repo.latest_id }}
            </a>
            <a :href="repo.repo_index_href" class="btn btn-sm btn-outline-secondary">
              All windows
            </a>
          </div>
        </div>
      </div>
      <p v-if="!filteredRepos.length" class="text-sm text-muted">
        No matching repositories found.
      </p>
    </div>

    <div v-else-if="props.payload.view === 'repo-windows'" class="card">
      <div class="card-body p-0">
        <div class="table-scroll">
          <table v-if="filteredWindows.length" class="table mb-0 text-sm">
            <thead>
              <tr>
                <th>Window</th>
                <th>Kind</th>
                <th>Period (UTC)</th>
                <th class="text-right">Artifacts</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="win in filteredWindows" :key="win.id">
                <td>
                  <a :href="win.report_href" class="font-semibold">{{ win.id }}</a>
                </td>
                <td><span class="badge badge-subtle-secondary">{{ win.kind }}</span></td>
                <td class="tabular-nums text-muted">{{ win.period }}</td>
                <td class="text-right">
                  <div class="inline-flex flex-wrap justify-end gap-1.5">
                    <a :href="win.report_href" class="btn btn-sm btn-primary">Report</a>
                    <a :href="win.summary_href" class="btn btn-sm btn-outline-secondary">Summary</a>
                    <a :href="win.data_href" class="btn btn-sm btn-outline-secondary">Data</a>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
          <p v-else class="p-4 text-sm text-muted">No published review windows match.</p>
        </div>
      </div>
    </div>

    <div v-else class="card">
      <div class="card-body p-0">
        <div class="table-scroll">
          <table v-if="filteredObjects.length" class="table mb-0 text-sm">
            <thead>
              <tr>
                <th>Artifact</th>
                <th class="text-right">Size</th>
                <th>SHA-256</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="obj in filteredObjects" :key="obj.href">
                <td><a :href="obj.href">{{ obj.name }}</a></td>
                <td class="text-right tabular-nums">{{ obj.size }}</td>
                <td class="font-mono text-xs text-muted">{{ obj.sha256 }}</td>
              </tr>
            </tbody>
          </table>
          <p v-else class="p-4 text-sm text-muted">No artifacts published in this section yet.</p>
        </div>
      </div>
    </div>

    <footer
      v-if="props.payload.json_href"
      class="mt-6 flex items-center justify-between border-t border-subtle pt-4 text-xs text-muted"
    >
      <span>Built with Vue 3, Hummingbird, and OpenUI</span>
      <a :href="props.payload.json_href">Machine-readable index.json</a>
    </footer>
  </main>
</template>
