"""The inbox lines of an image digest that Argo CD has not rolled (#4832).

`devops roadmap inbox` reads GitHub only, and a pod of the Service holds no cluster token. The
digest is the state of the cluster, so the command reads the Argo CD Application of the product
with the credentials of the workstation (`argo.client.read_application`) and passes the lines to
`read_inbox`. A pin that its registry tag no longer names is a line. A read that fails is one line
that says the read needs the cluster: the Service gains no credential, and the inbox still
renders.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import httpx2

from devops_cli.argo.image_pins import PinCheck, check_application_pins, short_digest
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.inbox import InboxLine
from devops_cli.roadmap.inbox_kind import InboxKind


def _line(application: str, subject: str) -> InboxLine:
    clear = MESSAGES.roadmap.inbox_clears["digest"].format(application=application)
    return InboxLine(InboxKind.DIGEST, None, None, subject, clear)


def _pin_line(application: str, check: PinCheck) -> InboxLine:
    subjects = MESSAGES.roadmap.inbox_subjects
    pinned = short_digest(check.pin.digest)
    if check.error is not None:
        subject = subjects["digest_unread"].format(
            image=check.pin.image, pinned=pinned, error=check.error
        )
    else:
        subject = subjects["digest_moved"].format(
            image=check.pin.image, pinned=pinned, current=short_digest(check.current or "")
        )
    return _line(application, subject)


def read_digest_lines(
    application: str,
    read: Callable[[str], Mapping[str, Any]],
    check: Callable[[Mapping[str, Any]], list[PinCheck]] = check_application_pins,
) -> list[InboxLine]:
    """The lines of the images of Application `application` that its registry tag no longer names.

    `read` gives the Application, and `check` compares each pin with its registry. A pin in step
    gives no line. A failed read gives one line that says the read needs the cluster, with the
    cause, and no other read follows.
    """
    try:
        found = read(application)
    except (DevOpsCLIError, httpx2.HTTPError) as exc:
        subject = MESSAGES.roadmap.inbox_subjects["digest_no_cluster"].format(
            application=application, error=exc
        )
        return [_line(application, subject)]
    return [_pin_line(application, pin) for pin in check(found) if not pin.in_step]


__all__ = ["read_digest_lines"]
