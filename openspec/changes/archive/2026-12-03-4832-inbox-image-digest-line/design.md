# Design

## Decisions

- **Read with the credentials of the caller.** `devops roadmap inbox` runs on a workstation, where `argocd.url` and the token of the keyring exist. A pod of the Service holds neither, so the read fails there and the line says that the read needs the cluster. This adds no credential to the Service, as the refined design asks.
- **A separate class `digest`.** The line is not about an item or a pull request, so it has no number and no age. A class of its own keeps the order, the counts and `--kind` the same for each line.
- **The gauge stays the same.** `COUNTED_KINDS` does not hold `digest`, so the Service sends no new series and makes no cluster read.
- **List the line once for each run.** The digest is the state of the cluster, so a run with several repositories lists it under the first one. `service.repos` order decides.
- **Reuse the pin check.** `check_application_pins` already compares each pin with the digest of its tag (#1997), so the inbox adds no registry reader. A registry that gives no digest gives a line with its cause: the same rule as the command.
- **Share `short_digest`.** The command and the inbox show a digest in the same short form.

## Rejected alternatives

- **A Kubernetes token or a credential in the cluster Secret for the Service.** It gives the Service cluster access for one line.
- **A separate host that runs the read.** It adds a service to run and to watch for one line.
- **A line for the repository of the Application.** The read has no repository when it fails, so the failure line would have no place.
- **Skip the line when the read fails.** The inbox would then say nothing about a state that it cannot see.
