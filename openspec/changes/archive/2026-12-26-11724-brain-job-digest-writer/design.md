# Design

## Context

The design of #9643 (`openspec/changes/archive/2026-12-13-9643-hosted-shared-project-brain/design.md`) names the key in row J of the key table, and decision 5 gives the rules of its entries. #9695 builds the reader.

## Decisions

### D1. The repair step writes the digest

The accept step and the review run after repair. A new approval gets into the digest of the next day, and a text that the review ends stays in the digest for one day. The issue gives the writer to the repair step, because the step runs in full in mode `plan`.

### D2. An entry whose note was deleted stays out at once

The tombstone of a note (#11736) waits until the accept step, which runs after repair, and mode `plan` applies none. A published note could then reach a job for one more day, or for as long as the mode is `plan`. The writer reads the pending proposals and leaves such an entry out. It uses the rule of the plan, so the tombstone of another client changes nothing.

### D3. A conflict is open while both entries are active

The verdict `conflict` writes the label `conflict_with` on both entries, and no verdict removes it. So the label alone does not say that the conflict is open. When one entry ended or left the store, the other one is right, and a job reads it.

### D4. GitHub answers only when the answer matters

The visibility of the repository changes the digest only when an approved private entry of its scope waits. Only then does the writer ask GitHub, through the lookup that the accept step uses. An answer that is not `private` counts as public, so a failed lookup never shows a private text.

### D5. What a job gets of an entry

The digest holds the identifier, the scope, the kind, the title, the body and the date of the last change. #9695 needs the scope to send a `wrong` flag. The provenance names a client and a session, so it stays in the store. A reader ignores a field that it does not know, so a later release can add one.

### D6. The size counts the stored text

The limit of 64 KiB counts the JSON text as the store gets it, where a letter outside ASCII is an escape of 6 bytes. A purge writes the same form, so a rewrite never makes the digest larger. An entry that does not fit is left out, and a smaller one after it can still get in. The log line `brain_jobdigest` gives the counts of the entries in the digest and of the ones that the limits leave out.

### D7. The purge uses `SET ... XX KEEPTTL`

`KEEPTTL` keeps the end of the digest. The key can also end between the read and the write, and `KEEPTTL` alone would then make a key with no end. `XX` writes only a key that is there.

## Risks

- The repair step makes two more reads for each repository (`HGETALL` of two entries hashes) and scans four pending hashes. The caps bound them: 2 MiB for a repository scope, 4 MiB for the owner scope.
- A purge in the middle of a repair step could bring an entry back into the digest. Both run under the Argo mutex `brain`, so they never overlap in the cluster.
