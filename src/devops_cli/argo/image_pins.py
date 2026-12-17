"""The images an Argo CD Application pins to a digest, and whether each tag still names it (#1997).

An Application can pin `<image>:<tag>@<digest>` in `spec.source.kustomize.images`, as Application
`devops` does with the pins that git holds and Renovate moves. When a tag moves or a writer of the
pins stops, the Application stays on the old digest and no condition says so. The check reads each
pin with a tag and a digest, asks the image's registry which digest the tag names now, and reports
each pin that differs or that the registry does not give.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import httpx2

from devops_cli.config.defaults import DEFAULT_HTTP_TIMEOUT_SECONDS
from devops_cli.docker.registry import tag_digest
from devops_cli.exceptions.docker import RegistryReadError
from devops_cli.exceptions.security import SSRFBlockedError
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client


@dataclass(frozen=True)
class ImagePin:
    """An image reference with a tag, and the digest the Application pins it to."""

    image: str
    digest: str


@dataclass(frozen=True)
class PinCheck:
    """One pin, the digest its tag names in the registry now, or why the registry gave none."""

    pin: ImagePin
    current: str | None = None
    error: str | None = None

    @property
    def in_step(self) -> bool:
        """Whether the Application runs the digest that its tag names now."""
        return self.error is None and self.current == self.pin.digest


def short_digest(digest: str) -> str:
    """The algorithm and the first 12 characters of `digest`, as a line of text shows it."""
    algorithm, _, value = digest.partition(":")
    return f"{algorithm}:{value[:12]}" if value else digest


@dataclass(frozen=True)
class KustomizeImageSpec:
    """One parsed `kustomize.images` override entry (`[<name>=]<newName>[:<newTag>][@<digest>]`)."""

    name: str
    new_name: str
    new_tag: str
    digest: str

    @property
    def reference(self) -> str:
        """The target image name and optional tag before any `@digest`."""
        return f"{self.new_name}:{self.new_tag}" if self.new_tag else self.new_name

    def to_kustomize_dict(self) -> dict[str, str]:
        """The `images` entry dictionary for a `kustomization.yaml` file."""
        spec: dict[str, str] = {"name": self.name}
        if self.new_name and self.new_name != self.name:
            spec["newName"] = self.new_name
        if self.new_tag:
            spec["newTag"] = self.new_tag
        if self.digest:
            spec["digest"] = self.digest
        return spec


def parse_kustomize_image(entry: str) -> KustomizeImageSpec:
    """Parse a kustomize image override string `[<name>=]<new name>[:<tag>][@<digest>]`."""
    lhs, sep, rhs = entry.partition("=")
    override = rhs if sep else lhs
    reference, _, digest = override.partition("@")
    repo_prefix, slash, tail = reference.rpartition("/")
    if ":" in tail:
        tag_name, _, tag = tail.partition(":")
        new_name = f"{repo_prefix}{slash}{tag_name}" if slash else tag_name
    else:
        new_name, tag = reference, ""
    return KustomizeImageSpec(
        name=lhs if sep else new_name,
        new_name=new_name,
        new_tag=tag,
        digest=digest,
    )


def _pin(entry: str) -> ImagePin | None:
    # A kustomize image override is `[<name>=]<new name>[:<tag>][@<digest>]`, and a tag is in the
    # last path component, after its `:`.
    spec = parse_kustomize_image(entry)
    if not spec.digest or not spec.new_tag:
        return None
    return ImagePin(image=spec.reference, digest=spec.digest)


def kustomize_image_pins(application: Mapping[str, Any]) -> list[ImagePin]:
    """Return the kustomize images of `application` that pin a tag to a digest.

    The images of `spec.source` and of each entry of `spec.sources` count. An entry with only a
    tag or only a digest pins no moving tag, so it is not a pin.
    """
    spec = application.get("spec")
    if not isinstance(spec, Mapping):
        return []
    sources = [spec.get("source"), *(spec.get("sources") or [])]
    pins: list[ImagePin] = []
    for source in sources:
        kustomize = source.get("kustomize") if isinstance(source, Mapping) else None
        images = kustomize.get("images") if isinstance(kustomize, Mapping) else None
        for entry in images or []:
            if (pin := _pin(str(entry))) is not None:
                pins.append(pin)
    return pins


def check_pins(pins: list[ImagePin], client: httpx2.Client, *, timeout: float) -> list[PinCheck]:
    """Ask each pin's registry which digest its tag names now.

    A registry that needs credentials, does not answer, or is on an address the client's egress
    level refuses gives a check with its error, not an exception: the other pins are still read.
    """
    checks: list[PinCheck] = []
    for pin in pins:
        try:
            checks.append(PinCheck(pin, current=tag_digest(pin.image, client, timeout=timeout)))
        except (RegistryReadError, SSRFBlockedError, httpx2.HTTPError) as exc:
            checks.append(PinCheck(pin, error=str(exc)))
    return checks


def check_application_pins(application: Mapping[str, Any]) -> list[PinCheck]:
    """Check each image that `application` pins against its public registry.

    An application with no pin sends no request. The client dials the public level only.
    """
    pins = kustomize_image_pins(application)
    if not pins:
        return []
    with http_client(EgressLevel.PUBLIC) as client:
        return check_pins(pins, client, timeout=DEFAULT_HTTP_TIMEOUT_SECONDS)
