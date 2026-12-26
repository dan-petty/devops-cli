# Tasks

## 1. Texts

- [x] 1.1 Give the present reason of the layout in the template and in the document.
  - Verification: `$ git grep -nE 'each fires|as an init container did' -- k8s/devops docs/CLUSTER.md` prints nothing
- [x] 1.2 Keep the layout of the template.
  - Verification: `$ uv run pytest -q -n 0 tests/k8s -k stage`
