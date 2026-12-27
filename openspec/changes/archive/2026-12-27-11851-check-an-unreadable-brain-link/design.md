# Design

## Decisions

- **The rule is `source` and not `schema`.** After `refused:schema` the client keeps the record in its quarantine and sends it again to a newer release. No release takes a source that cannot be read, so the record must not stay there.
- **The accept step keeps the entry.** A record that an older endpoint took is written with its link and `checked: false`. A refusal at this step would lose a text for one bad link, and the flag already says that nobody saw the page.
- **A port is part of the address.** `urlsplit` reads `https://host:port/` and refuses the port only when a caller asks for it, so the check asks for it.
- **A failed request says nothing about the entry.** The check catches the errors of the HTTP client and of the address guard, logs the class of the error with no address, and gives `checked: false`. Before, a host that was down stopped the run.
- **A read stops after 10 seconds.** The default read limit of the HTTP client is one hour, for a model answer. The Workflow of the daily tasks ends after 50 minutes, so one silent host would stop each run.
- **The lines of the gate are the lines of #9696.** Both changes need them, and equal lines merge with no conflict.

## Rejected alternatives

- **Catch each error in `run_proposals`.** The run would still stop at the same proposal, and only the message would change.
- **Drop the bad link.** The curator then sees an entry with a source less than its writer gave.
