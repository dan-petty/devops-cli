"""Each image-pins test digest is stored once in tests/fixtures/image_pins/digests.yaml (#6067)."""

from __future__ import annotations

import re

from tests.support.paths import REPO_ROOT

_DIGEST_PATTERN = re.compile(r"sha256:[0-9a-f]{64}")


def test_image_pins_tests_hold_no_digest_literal() -> None:
    """`tests/k8s/test_image_pins.py` reads every sha256 digest from `digests.yaml` and holds no
    `sha256:<64-hex>` literal."""
    source = (REPO_ROOT / "tests" / "k8s" / "test_image_pins.py").read_text(encoding="utf-8")
    matches = _DIGEST_PATTERN.findall(source)
    assert matches == []
