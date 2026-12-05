# Tasks

## 1. Documents

- [x] 1.1 Update the Stop switch sentence in `docs/CLUSTER.md` so a restart keeps the halt, hourly budget, and failed rounds count
  - Kind: other.
  - Verification: `$ ! git grep -n -F "A restart clears the halt" docs/CLUSTER.md && git grep -n -F "A restart keeps the halt" docs/CLUSTER.md && uv run devops docs check`
