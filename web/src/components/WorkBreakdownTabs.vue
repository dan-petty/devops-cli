<script setup lang="ts">
import { computed, ref } from "vue";

export interface IssueRow {
  number: number;
  title: string;
  action: string;
  state: string;
  labels: string[];
  milestone?: string;
}

export interface PullRow {
  number: number;
  title: string;
  labels: string[];
  milestone?: string;
}

export interface ReleaseRow {
  tag: string;
  name?: string;
  date?: string;
  prerelease?: boolean;
}

export interface LabelRow {
  label: string;
  family: string;
  issues_opened: number;
  issues_closed: number;
  pulls_merged: number;
  total: number;
}

const props = defineProps<{
  issues: IssueRow[];
  pulls: PullRow[];
  releases: ReleaseRow[];
  labels: LabelRow[];
}>();

type TabId = "issues" | "pulls" | "releases" | "labels";
const defaultTab = (): TabId => {
  if (props.issues.length) return "issues";
  if (props.pulls.length) return "pulls";
  if (props.releases.length) return "releases";
  return "labels";
};

const activeTab = ref<TabId>(defaultTab());
const query = ref("");
const pageSize = 25;
const visibleLimit = ref(pageSize);

function switchTab(tab: TabId) {
  activeTab.value = tab;
  visibleLimit.value = pageSize;
}

const normQuery = computed(() => query.value.trim().toLowerCase());

const filteredIssues = computed(() => {
  if (!normQuery.value) return props.issues;
  return props.issues.filter(
    (r) =>
      String(r.number).includes(normQuery.value) ||
      r.title.toLowerCase().includes(normQuery.value) ||
      r.labels.some((l) => l.toLowerCase().includes(normQuery.value)),
  );
});

const filteredPulls = computed(() => {
  if (!normQuery.value) return props.pulls;
  return props.pulls.filter(
    (r) =>
      String(r.number).includes(normQuery.value) ||
      r.title.toLowerCase().includes(normQuery.value) ||
      r.labels.some((l) => l.toLowerCase().includes(normQuery.value)),
  );
});

const filteredReleases = computed(() => {
  if (!normQuery.value) return props.releases;
  return props.releases.filter(
    (r) =>
      r.tag.toLowerCase().includes(normQuery.value) ||
      (r.name || "").toLowerCase().includes(normQuery.value),
  );
});

const filteredLabels = computed(() => {
  if (!normQuery.value) return props.labels;
  return props.labels.filter(
    (r) =>
      r.label.toLowerCase().includes(normQuery.value) ||
      r.family.toLowerCase().includes(normQuery.value),
  );
});
</script>

<template>
  <div class="card mt-4">
    <div class="card-header flex flex-wrap items-center justify-between gap-3 px-4 pt-3 pb-0">
      <ul class="nav nav-tabs border-b-0" role="tablist">
        <li class="nav-item" role="presentation">
          <button
            type="button"
            class="nav-link"
            :class="{ active: activeTab === 'issues' }"
            role="tab"
            @click="switchTab('issues')"
          >
            Issues <span class="badge badge-subtle-secondary ml-1">{{ props.issues.length }}</span>
          </button>
        </li>
        <li class="nav-item" role="presentation">
          <button
            type="button"
            class="nav-link"
            :class="{ active: activeTab === 'pulls' }"
            role="tab"
            @click="switchTab('pulls')"
          >
            Pull requests <span class="badge badge-subtle-secondary ml-1">{{ props.pulls.length }}</span>
          </button>
        </li>
        <li class="nav-item" role="presentation">
          <button
            type="button"
            class="nav-link"
            :class="{ active: activeTab === 'releases' }"
            role="tab"
            @click="switchTab('releases')"
          >
            Releases <span class="badge badge-subtle-secondary ml-1">{{ props.releases.length }}</span>
          </button>
        </li>
        <li class="nav-item" role="presentation">
          <button
            type="button"
            class="nav-link"
            :class="{ active: activeTab === 'labels' }"
            role="tab"
            @click="switchTab('labels')"
          >
            Label values <span class="badge badge-subtle-secondary ml-1">{{ props.labels.length }}</span>
          </button>
        </li>
      </ul>
      <div class="pb-2">
        <input
          v-model="query"
          type="search"
          class="form-control form-control-sm"
          placeholder="Filter by title, #number, or label..."
          aria-label="Filter work items"
        />
      </div>
    </div>

    <div class="card-body p-4">
      <div v-if="activeTab === 'issues'" class="table-scroll">
        <table v-if="filteredIssues.length" class="table table-sm mb-0 text-sm">
          <thead>
            <tr>
              <th>#</th>
              <th>Issue</th>
              <th>Activity</th>
              <th>Labels</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in filteredIssues.slice(0, visibleLimit)" :key="item.number">
              <td class="tabular-nums font-mono text-xs">#{{ item.number }}</td>
              <td>{{ item.title }}</td>
              <td>
                <span
                  class="badge"
                  :class="
                    item.action.includes('closed')
                      ? 'badge-subtle-success'
                      : 'badge-subtle-info'
                  "
                >
                  {{ item.action.replace(/_/g, " ") }}
                </span>
              </td>
              <td>
                <div class="flex flex-wrap gap-1">
                  <span
                    v-for="lbl in item.labels"
                    :key="lbl"
                    class="badge badge-subtle-secondary text-xs"
                  >
                    {{ lbl }}
                  </span>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-else class="m-0 text-sm text-muted">No matching issues in this window.</p>
        <div v-if="filteredIssues.length > visibleLimit" class="mt-3">
          <button
            type="button"
            class="btn btn-sm btn-outline-secondary"
            @click="visibleLimit += pageSize"
          >
            Show more ({{ filteredIssues.length - visibleLimit }} remaining)
          </button>
        </div>
      </div>

      <div v-else-if="activeTab === 'pulls'" class="table-scroll">
        <table v-if="filteredPulls.length" class="table table-sm mb-0 text-sm">
          <thead>
            <tr>
              <th>#</th>
              <th>Merged pull request</th>
              <th>Labels</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in filteredPulls.slice(0, visibleLimit)" :key="item.number">
              <td class="tabular-nums font-mono text-xs">#{{ item.number }}</td>
              <td>{{ item.title }}</td>
              <td>
                <div class="flex flex-wrap gap-1">
                  <span
                    v-for="lbl in item.labels"
                    :key="lbl"
                    class="badge badge-subtle-secondary text-xs"
                  >
                    {{ lbl }}
                  </span>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-else class="m-0 text-sm text-muted">No matching pull requests in this window.</p>
        <div v-if="filteredPulls.length > visibleLimit" class="mt-3">
          <button
            type="button"
            class="btn btn-sm btn-outline-secondary"
            @click="visibleLimit += pageSize"
          >
            Show more ({{ filteredPulls.length - visibleLimit }} remaining)
          </button>
        </div>
      </div>

      <div v-else-if="activeTab === 'releases'" class="table-scroll">
        <table v-if="filteredReleases.length" class="table table-sm mb-0 text-sm">
          <thead>
            <tr>
              <th>Tag</th>
              <th>Name</th>
              <th>Date (UTC)</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in filteredReleases.slice(0, visibleLimit)" :key="item.tag">
              <td class="font-mono text-xs font-semibold">{{ item.tag }}</td>
              <td>{{ item.name || item.tag }}</td>
              <td class="tabular-nums text-xs text-muted">{{ item.date || "-" }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="m-0 text-sm text-muted">No matching releases in this window.</p>
        <div v-if="filteredReleases.length > visibleLimit" class="mt-3">
          <button
            type="button"
            class="btn btn-sm btn-outline-secondary"
            @click="visibleLimit += pageSize"
          >
            Show more ({{ filteredReleases.length - visibleLimit }} remaining)
          </button>
        </div>
      </div>

      <div v-else class="table-scroll">
        <table v-if="filteredLabels.length" class="table table-sm mb-0 text-sm">
          <thead>
            <tr>
              <th>Label</th>
              <th>Family</th>
              <th class="text-right">Opened</th>
              <th class="text-right">Closed</th>
              <th class="text-right">PRs</th>
              <th class="text-right">Total</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in filteredLabels.slice(0, visibleLimit)" :key="item.label">
              <td><span class="badge badge-subtle-primary">{{ item.label }}</span></td>
              <td class="text-xs text-muted">{{ item.family }}</td>
              <td class="text-right tabular-nums">{{ item.issues_opened }}</td>
              <td class="text-right tabular-nums">{{ item.issues_closed }}</td>
              <td class="text-right tabular-nums">{{ item.pulls_merged }}</td>
              <td class="text-right tabular-nums font-semibold">{{ item.total }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="m-0 text-sm text-muted">No matching label breakdown rows.</p>
        <div v-if="filteredLabels.length > visibleLimit" class="mt-3">
          <button
            type="button"
            class="btn btn-sm btn-outline-secondary"
            @click="visibleLimit += pageSize"
          >
            Show more ({{ filteredLabels.length - visibleLimit }} remaining)
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
