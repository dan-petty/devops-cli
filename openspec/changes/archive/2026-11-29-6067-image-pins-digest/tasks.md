# Tasks

## 1. Behavior

- [x] 1.1 Add `tests/fixtures/image_pins/digests.yaml`, add `tests/invariants/test_image_pin_digests.py`, update `tests/k8s/test_image_pins.py` to read digests from `digests.yaml`, and add failing tests for fixed-tag unpinned images vs pinned, managed, and cluster-only images
  - Verification: `pytest tests/invariants/test_image_pin_digests.py tests/k8s/test_image_pins.py`
- [x] 1.2 Implement `names_digest`, `ImagePins.unpinned`, operator-versioned exclusion, `MESSAGES.k8s.image_pins_unpinned`, `k8s_image_pins` refusal, and `research/render.py` update
  - Verification: `pytest tests/invariants/test_image_pin_digests.py tests/k8s/test_image_pins.py tests/k8s/test_empty_environment_tree.py`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md`, `docs/SDLC.md`, `docs/SERVICE_PATTERNS.md`, and `devops k8s image-pins` docs
  - Verification: `uv run --no-sync devops ci --only lint,format,typecheck,docs,openspec,constructs,test-tree,startup-imports`
