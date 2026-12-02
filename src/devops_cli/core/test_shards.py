"""Print the test files of one shard of the suite: `python -m devops_cli.core.test_shards <shard> <shards>`.

`make test SHARD=<k> SHARDS=<n>` passes the list to pytest (#3050, #2371).
"""

from __future__ import annotations

import sys
from pathlib import Path

from devops_cli.core.test_selection import shard_test_files


def main(argv: list[str]) -> int:
    """Print the sorted test files of shard `argv[0]` of `argv[1]`, one line, space separated."""
    shard, shards = int(argv[0]), int(argv[1])
    print(*shard_test_files(shard, shards, Path.cwd()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
