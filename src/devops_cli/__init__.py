"""DevOps CLI — manage repos, SSH keys, Kubernetes, and more.

The initializer turns the pydantic plugins off except the one of this tree, so no plugin of a
dependency loads at each start. A value of `__all__`, `1` or `true` stays as it is, because pydantic
reads those three as "no plugin". Any other value keeps its names, and the plugin of this tree is
appended when the value does not name it (#8514).
"""

from __future__ import annotations

import os
from typing import Any

_PLUGIN: str = "logfire-plugin"
# pydantic reads these three values as "no plugin" and every other value as a list of names.
_EVERY_PLUGIN_OFF = frozenset({"__all__", "1", "true"})

_existing_plugins = os.environ.get("PYDANTIC_DISABLE_PLUGINS")
if not _existing_plugins:
    os.environ["PYDANTIC_DISABLE_PLUGINS"] = _PLUGIN
elif _existing_plugins not in _EVERY_PLUGIN_OFF and _PLUGIN not in _existing_plugins.split(","):
    os.environ["PYDANTIC_DISABLE_PLUGINS"] = f"{_existing_plugins},{_PLUGIN}"

__version__: str


def __getattr__(name: str) -> Any:
    if name == "__version__":
        from devops_cli.config.metadata import get_version

        return get_version()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
