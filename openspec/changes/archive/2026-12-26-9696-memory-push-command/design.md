# Design

## Context

The notes of one checkout are in a folder that the harness names from the path of the checkout. The brain holds each note under an identifier that the client can compute, with a rev of its text. The brain gives the client the identifiers, the revs and the states of all its entries and proposals.

## Decisions

### D1. The checkout is the main checkout of the working folder

The command resolves the repository of the working folder, and then the main checkout of a linked worktree. `main_worktree_root()` is not used: for a clone in the folder `repos/` of a workspace it gives the workspace, which has another folder of notes. The command has no `--repo`. With the name of another repository, each entry of that repository would look like a deleted note.

### D2. The sources also come from the short forms

The accept step refuses a proposal with no source. Most notes name an item as `#12` or `owner/name#12`, and an ADR as `ADR 0044`. The push makes a typed link from a short form when it can name one place only. A plain `#12` in a note that also names another repository of `service.repos` could be an item of that one, so it gives no source. The accept step still checks each link.

### D3. The harness of a row decides which entry can end

An entry ends only when its row names this repository, the adapter `memory` and a harness whose folder holds a note and was read to its end. The rows of an older endpoint name no harness, so the push ends nothing there.

### D4. One entry can always end

The limit is 10 % of the active and waiting entries that one harness has for the repository, but at least 1. Each other entry of the client does not count: a retired one, one of another repository, one of `brain add` and one of the other harness. This push cannot end them, so they would make the limit wider. With fewer than 10 entries, a limit of 10 % would refuse the end of one deleted note. A note that goes to another scope does not count, because the brain keeps its text.

### D5. The rule of a held note decides about its older text

A note can have an entry already when a rule starts to hold it back. For `no_source`, `unparseable`, `too_large` and `duplicate_key` the older text stays, because it broke no rule. For each other rule (a secret, a private name, `type: user`) the older text must not stay in the brain, so its entry ends. An entry that cites `entry:<id>` now also stays: the note became a copy of the brain. A note whose file is now a symbolic link is not gone, so its entry stays too.

### D6. A private name holds a note back

The gate marks a text with a private name as private, and `brain add` sends it. The push holds it back. A person chose the text of `brain add`, and nobody reads each note before a push. The label `security` holds no note back, because the class keeps the entry private and out of the review for public.

### D7. The quarantine keeps no text of a note

The quarantine of a write keeps the record, so that nothing is lost. The text of a note is still in the memory folder. So the line of a held note has the rule, the identifier and the repository only. After a refusal for its form the line also has the rev and the `max_schema` of the endpoint, and the push sends the note again when one of them changes.

### D8. The gitleaks run needs its own folder

The push writes the notes that passed the gate into a temporary folder and runs gitleaks once on it with the rules of the package. The word `gitleaks:allow` turns a rule off for its line, so the push changes this word in the copy.

### D9. One checkout of a repository pushes

The brain knows the client and the repository of an entry, and not the checkout. Two checkouts of a repository on one workstation have two folders of notes, so each push would end the entries of the other. The skill and the message of a stopped push say to push from one checkout only. A name of the checkout in each entry would be a change of the record, and no person has asked for two checkouts.

### D10. A note that no command can take is held back

The endpoint gives the text of a note to a command as an argument. A NUL byte, half a character or a leading hyphen of the name makes that call fail, and a failed call ends the push. Each push would then stop at the same note. So the reader finds these notes first and holds them back as `unparseable`.

## Rejected alternatives

- **A state file with the sent notes.** A lost file or a restore of the store would need a repair. `own_ids` in `src/devops_cli/roadmap/brain_durable.py` gives the same facts in one call.
- **The identifier with no harness check.** A test with the entry of a Kilo note and no Kilo folder ended that entry (`test_only_an_entry_of_this_repository_and_this_command_can_end`).
- **Only typed links and web addresses as sources.** 24 of 326 notes would have a source.
- **A 10 % limit with no minimum.** The issue wants one tombstone for one deleted note of three, which is 33 %.
- **The `name` of the front matter as the name of a note.** The file name is unique in its folder and always present. 6 of 320 notes have another `name` in the front matter.
- **An MCP tool.** The push reads files of the home folder and sends them away. A model must not start that because a text asks for it.
