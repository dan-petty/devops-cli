# Design

## Decisions

- **One function selects the files.** `export_files(service)` gives the files of one export. The write, the check and the dry run read it, so the three agree.
- **The file goes to the root of the directory.** Its name is `<service>.css`, the name that the package and the copies have.
- **The option takes the type `HostedService`.** `HOSTED_UIS` is `get_args(HostedService)`. A new service in that type is a new value of the option, with no change of the command.
- **`HostedService` is a plain alias and not a `type` statement.** With Typer 0.34.0, a probe of the two forms printed `--service <HostedService>` for the `type` statement and `--service <argocd|gitea>` for the plain alias. A user needs the values.
- **The option selects the file with the automatic theme.** `hosted_css(service)` has the mode `auto` as its default, and it is the one mode that the two services have.

## Rejected alternatives

- **A second command.** It repeats the target directory, the check and the dry run of `src/devops_cli/commands/design.py`.
- **The hosted stylesheets in each export.** Each repository with a copy of the design base then gets two files that it does not use, and its check fails until it takes them: `changed_export_files` names each absent file.
- **An enum for the services.** It is a second list beside the `HostedService` type, which `hosted_css` and its tests read.
- **An option for the standalone light and dark files of Argo CD.** #12143 names no user of them.
