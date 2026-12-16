"""Keep a process's own environment and memory from a child of the same user (#2667).

A roadmap step runs code of a pull request as a child of its own process, with the same user.
That user can read `/proc/<job pid>/environ`, where the secrets of the container are, and the
job's memory through `/proc/<job pid>/mem`. The kernel refuses both for a process that is not
dumpable, unless the reader holds `CAP_SYS_PTRACE`: the same protection `ssh-agent` and
`gpg-agent` use. `prctl(PR_SET_DUMPABLE, 0)` clears the flag. A child that the process starts
later gets the flag set again on its own `exec`, so the process's work is not changed.

The standard library has no `prctl`, and `python-prctl` is unmaintained, so `ctypes` makes the
call. It is Linux only: the pod of a runner Job is Linux. `CDLL(None)` gives the symbols that the
process loaded, the C library too, and starts no program, where `ctypes.util.find_library` starts
`ldconfig -p` (#9270).

The runner Job runs each phase in its own container (#3700, ADR 0061). The agent phase holds the
model key and no GitHub credential, and mounts no state folder of the other phases. `prepare` and
`publish` hold the App key and run no code of the pull request.

The call covers this process only. In a `container` or `containerSet` template of Argo, process 1
of the container is `argoexec emissary`, the parent of this process. It holds the variables of the
container and stays readable, so a child can read them from `/proc/1/environ` (`SECURITY.md`).
"""

from __future__ import annotations

import ctypes
import os
import sys

from devops_cli.exceptions import RoadmapImplementError
from devops_cli.lang import MESSAGES

# `PR_SET_DUMPABLE` of <linux/prctl.h>.
_PR_SET_DUMPABLE = 4


def _prctl(option: int, argument: int) -> int:
    """Call libc's `prctl(option, argument, 0, 0, 0)` and return its result, -1 on an error."""
    libc = ctypes.CDLL(None, use_errno=True)
    result: int = libc.prctl(option, argument, 0, 0, 0)
    return result


def deny_environment_reads() -> None:
    """Clear the dumpable flag of this process, so a child of the same user cannot read its
    `/proc` environment or memory. Raises `RoadmapImplementError` when the platform is not Linux
    or the kernel refuses."""
    if sys.platform != "linux":
        raise RoadmapImplementError(
            MESSAGES.roadmap.implement_hardening_failed.format(reason=sys.platform)
        )
    if _prctl(_PR_SET_DUMPABLE, 0) != 0:
        reason = os.strerror(ctypes.get_errno())
        raise RoadmapImplementError(
            MESSAGES.roadmap.implement_hardening_failed.format(reason=reason)
        )


__all__ = ["deny_environment_reads"]
