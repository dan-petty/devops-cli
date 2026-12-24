# Tasks

## 1. The second attempt

- [x] 1.1 Add the tests of a second reply, of two cut replies and of the spend records, which fail on the base, and add `CutReplyRetry` to `run_structured_output`
  - Verification: `$ uv run pytest tests/ai/client/test_ai_client_structured.py tests/ai/client/test_agent_factory.py -q`
- [x] 1.2 Add the tests of a cut reply of an investigation and of the refine judge, which fail on the base, and add `CutReplyRetry` to `investigate`
  - Verification: `$ uv run pytest tests/roadmap/refine/test_roadmap_refine_investigation.py tests/roadmap/refine/test_roadmap_refine_judge_limits.py -q`

## 2. The cap

- [x] 2.1 Add the test of the cap, which fails on the base, and set the cap in the two ConfigMaps
  - Verification: `$ uv run pytest tests/k8s/test_k8s_configmap.py -q`

## 3. Documents

- [x] 3.1 Write the second attempt in the documents
  - Verification: `$ uv run devops docs check`
