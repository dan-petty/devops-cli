# Change: Refuse fixed-tag images with no digest in image-pins

## Why

`devops k8s image-pins` currently refuses only images with the `latest` tag or no tag when a digest is absent. A registry can move a fixed tag such as `1.2.3` between pulls, violating rule SC5 and SEC-4. Meanwhile, image-pins test sources contain literal `sha256` digests instead of reading them from one fixture.

## What Changes

- **Refuse unpinned fixed-tag images**: Require a `sha256` digest on every rendered non-managed, non-cluster-only image whose tag comes from the `image` reference itself, failing before any registry request with an error naming each unpinned image, its Applications, and the missing digest.
- **Keep cluster-only, updater, and version-field exceptions**: Keep `ImageUpdater` / `--managed` exceptions, cluster-only registry exceptions, and operator objects whose tag comes from a sibling `version` or `Plan.spec.version` field (`#7455`).
- **Centralize test digests**: Store test `sha256` digests once in `tests/fixtures/image_pins/digests.yaml` and add `tests/invariants/test_image_pin_digests.py` so `tests/k8s/test_image_pins.py` holds no literal `sha256` digest.
- **Update documentation**: Update `docs/CLUSTER.md`, `docs/SDLC.md`, `docs/SERVICE_PATTERNS.md`, and the `devops k8s image-pins` help/research docstrings to reflect the digest requirement.

## Impact

- Affected specs: `k8s-image-pins`
- Affected code: `src/devops_cli/k8s/image_pins.py`, `src/devops_cli/commands/k8s/image_pins.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/research/render.py`
- Affected tests & fixtures: `tests/fixtures/image_pins/digests.yaml`, `tests/k8s/test_image_pins.py`, `tests/invariants/test_image_pin_digests.py`
- Affected docs: `docs/CLUSTER.md`, `docs/SDLC.md`, `docs/SERVICE_PATTERNS.md`, regenerated CLI docs if needed
