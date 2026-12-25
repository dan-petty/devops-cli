# Design

## Decisions

- **Repair the code and keep the 5 tests as they are.** The 4 MCP tests expect a relative path to name a file of the checkout that they run in, and the `repomap` test expects the command to read that checkout. Both expectations are correct at each place of the checkout. The code gave another file.
- **Use `find_repo_root`, which exists.** It gives the nearest folder that holds `.git` or `pyproject.toml`, and with no such folder the working directory. `repomap` already takes its ignore rules from it.
- **The path check never becomes wider.** `find_worktree_root` starts at the same nearest folder and only climbs from there. So the root of `find_repo_root` is the same folder or a folder inside it.
- **Leave `find_worktree_root` as it is.** The decision of #7369 keeps it for the commands that work on the workspace, and `tests/commands/test_repos.py` asserts it.
- **Change `diagram` and `ast graph` too.** They take their default root with the same call and give the workspace in a clone. No present test showed it.

## Rejected alternatives

- **Isolate the 5 tests from the place of the checkout.** The tests would pass, and an MCP server in a clone would still give the file of the workspace.
- **Change `find_worktree_root`.** It breaks the commands and the tests that need the workspace.
- **Take the root of `find_gate_root`, with `find_worktree_root` outside git.** `find_gate_root` reads `.git` only. For a project folder with a `pyproject.toml` and no `.git`, below a home folder that is a Git repository, it gives the home folder. The path check gave the project before (#617), so a model could then read `~/.ssh`. #7311 also refused a new function `find_checkout_root`.

## Risks

- A model that uses a server in a clone can no longer name a folder of the workspace, such as `base_dir` of `repos_list`. The default of such an option comes from the configuration and is not confined, so the call with no value works as before.
- Other callers of `find_worktree_root` keep the workspace as their root. This change does not judge them.
