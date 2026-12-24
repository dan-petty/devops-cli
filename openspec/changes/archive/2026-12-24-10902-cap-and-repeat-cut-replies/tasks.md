# Tasks

## 1. The second run

- [x] 1.1 Add the tests of a second reply and of two cut replies, which fail on the base, and start the run again in `run_structured_output`
  - Verification: `$ uv run pytest tests/ai/client/test_ai_client_structured.py -q`

## 2. The cap

- [x] 2.1 Add the test of the cap, which fails on the base, and set the cap in the two ConfigMaps and in the review defaults
  - Verification: `$ uv run pytest tests/k8s/test_k8s_configmap.py -q`

## 3. Documents

- [x] 3.1 Write the second run and the cap in the documents
  - Verification: `$ uv run devops docs check`
