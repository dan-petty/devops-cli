# Design: Require sha256 digests on fixed-tag images in image-pins

## Context

`src/devops_cli/k8s/image_pins.py` parses YAML documents into `ImagePins(pinned, managed, local, latest, planned, fetches)`. Currently `_sorted_pins` puts any non-managed image that does not match `names_latest` and is not on a local registry into `pins.pinned`, even when it has a fixed tag without a `@sha256:` digest. Additionally, `tests/k8s/test_image_pins.py` embeds literal `sha256:...` digests directly in Python source.

## Goals / Non-Goals

- Goals:
  - Refuse non-managed, non-local images whose reference names a tag without a `@sha256:` digest before any registry request runs.
  - Preserve existing behavior for `--managed` / `ImageUpdater`, cluster-only registries (`is_local_registry`), `latest`/untagged images (`names_latest`), and operator resources whose untagged `image` takes its version from a sibling `version` or `Plan.spec.version` field (`#7455`).
  - Keep a dedicated refusal message for missing digests (`image_pins_unpinned`) that names the image, its Applications, and the missing digest without falsely claiming `latest`.
  - Store every test digest once in `tests/fixtures/image_pins/digests.yaml` and enforce zero `sha256:[0-9a-f]{64}` literals in `tests/k8s/test_image_pins.py`.
- Non-Goals:
  - Modifying manifests or Renovate rules in `dan-petty/homelab` or `dan-petty/infra`.
  - Changing the `k8s/devops/` manifests (third-party images there already carry `tag@sha256:digest`).

## Decisions

- **Separate `unpinned` bucket on `ImagePins`**: Add `unpinned: dict[str, tuple[str, ...]] = field(default_factory=dict)` to `ImagePins` and `names_digest(image: str) -> bool` checking a valid `@sha256:<64 hex>` digest. `_sorted_pins` classifies non-managed images into `latest` (`names_latest`), `local` (`is_local_registry`), `unpinned` (explicit-tag images with `not names_digest`), and `pinned` (images with a `sha256` digest or untagged operator images versioned via `version` / `Plan.spec.version`).
- **Two refusal messages**: Keep `image_pins_latest` for `pins.latest` and add `image_pins_unpinned` for `pins.unpinned`, checked before resolving any image in `k8s_image_pins`. Update `research/render.py` to also yield `pins.unpinned`.
- **Single-source test digests**: Load `tests/fixtures/image_pins/digests.yaml` via `importlib.resources.files("tests")` in `tests/k8s/test_image_pins.py`, keep `chart_render.yaml` tag-only with `_chart_answers` injecting Alertmanager's digest from `digests.yaml`, and add `tests/invariants/test_image_pin_digests.py`.

## Risks / Trade-offs

- Existing unit tests in `tests/k8s/test_image_pins.py` that passed fixed-tag images without digests (`_CLOUDFLARED`, `_ALERTMANAGER`, `product:2.0`, etc.) must be updated to attach digests from `digests.yaml` so they test the pinned path while new/updated tests verify the unpinned refusal path.
