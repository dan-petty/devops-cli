# Design

## Decisions

- Add `check: Annotated[bool, typer.Option("--check", help="Exit 1 with unified diff when rendered files differ; write nothing.")] = False` to `render_cmd`.
- Check `if check and apply:` before reading inputs and raise `typer.BadParameter("--check and --apply are mutually exclusive.")` so Typer exits with code 2 and leaves every file untouched.
- After writing `diff` to `sys.stdout`, add `if check: raise typer.Exit(1)` before the `if apply:` block so stale regions fail with exit code 1 while current regions return exit code 0 before `sys.stdout.write(diff)`.

## Rejected alternatives

- Returning exit code 0 with a warning under `--check`: rejected because CI checks require non-zero status on stale rendered regions.
- Silently letting `--apply` or `--check` override the other when both flags are given: rejected because combining read-only check mode and mutating apply mode is ambiguous and error-prone.
