# Proposal: #12143

## Why

`devops design export` writes the files of the design base, but not the stylesheet of a hosted service (`argocd.css`, `gitea.css`). A repository that uses one copies it by hand, and no check finds an old copy. #12143 names a copy of `argocd.css` from release 0.416.1 that differs from the package in 125 lines.

## What Changes

- `devops design export` gets the option `--service` with the values `argocd` and `gitea` and no default. With it, the command writes `<service>.css` to the directory and no other file.
- With `--service`, `--check` compares the bytes of that file only, and a dry run names that file only. The message about an old copy gives the command with its `--service` option.
- A call without the option writes and checks the same files as before.
- `docs/DESIGN.md` gives the two commands in "Use the CSS in another repository", and "Hosted service UIs" points to them.
- `HOSTED_UIS` comes from the values of the type `HostedService`, so the package has one list of the services. The change deletes the second list and no other internal code. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `design-tokens`: the export command writes and checks the stylesheet of one hosted service.

## Impact

- Changed: `src/devops_cli/design/export.py`, `src/devops_cli/design/hosted.py`, `src/devops_cli/commands/design.py`, the help and the messages of the command, `docs/DESIGN.md`, the generated command pages and `tests/commands/test_design_export.py`.
- No new dependency, setting, token or network access.
- Each other repository adds the check of its copy with its own item.

## Feasibility

**Premise verdict:** holds

- `src/devops_cli/design/export.py` at e5cafd31b has one fixed list of files, `ALL_EXPORT_FILES`, and it holds no hosted stylesheet.
- `src/devops_cli/design/hosted/` holds `argocd.css` and `gitea.css`, and `hosted_css(service)` returns the text of each one.
- Typer 0.34.0 takes a `Literal` as the type of an option. A probe with the value `x` printed `'x' is not one of 'argocd', 'gitea'`.

## Existing Tool Considered

The alternatives check of #12143 ran four searches and found no tool that writes a file from the data of a Python package and compares its bytes. Renovate compares a file with a release, but it needs one rule for each copy and does not write the file. The command and its check exist, so the change extends them. The issue gives the cost: about 4,000 tokens and 2 hours to build, keep and fix it.
