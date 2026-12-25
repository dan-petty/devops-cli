# Tasks

## 1. Due check and lane

- [x] 1.1 Take New task items of trusted authors, and hold a text that a run ended on
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_task_row.py`
- [x] 1.2 Take the next item when a failed Workflow holds one, and end a transient fault with exit code 75
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_task_row.py`

## 2. Agent and publish step

- [x] 2.1 Work in a clone, count new tokens, and answer near a limit
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_task_agent.py`
- [x] 2.2 Record each run that leaves the item open, and write the reason of a stop
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_task_publish.py`

## 3. Cluster

- [x] 3.1 Set the mode, the window and the time limit, and give the pod the paths to the search and the browser
  - Verification: `$ uv run pytest tests/k8s/test_roadmap_task_template.py`

## 4. Documents

- [x] 4.1 Update `docs/roadmap/task.md` and the pages that name the row
  - Verification: `$ uv run devops docs check`
