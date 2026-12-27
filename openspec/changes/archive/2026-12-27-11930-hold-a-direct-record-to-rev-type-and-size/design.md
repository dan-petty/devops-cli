# Design

## The rev comes from the text

`check_request` gives the rev that `propose` makes for the same request, and the writer takes this one. A record with another rev is not refused: a rule of an older release for the rev is no fault of its text, and the next push of the note then answers `known`.

## A text that the entry holds

The rev of a text with no note covers its body only. `propose` answers `known` for the judged body with a new title, so only a direct write or a lost race brings such a record to the accept step. The writer compares the rev inside its `WATCH` with the entry of the same scope. An entry of another scope moves as before, and the text of a deleted note counts as new, as in `propose`.

The decision is a refusal, because the title and the links of the proposal come to no entry. It counts as `refused_gate`.

## The verdicts go before the texts

The rev alone does not protect the title. Two records can first take the judged text away and then bring its body back with another title. The entry then has the judged rev and a title that nobody read. A tombstone, and a record in another scope, can take the text away too.

So a run decides each waiting verdict before it writes a text. Only the accept step writes the text of a proposal. At each point where a failure can end a run, no text is written yet, or no verdict that the run read still waits. A client can cause such a failure: it changes the type of its own pending key.

- **Two scopes.** A text takes an entry only into its own scope. So only a text of the scope of the verdict can bring the entry back, and it comes after the verdict.
- **A pair.** The second entry also has its text from before the run.
- **A tombstone before a verdict.** The writer refuses most verdicts because of the state of an ended entry. It takes a `restore`, and an `update` of the curator brings the note back. So a run still refuses each proposal of the curator for an entry that it ended (#11736).
- **A label of a pair.** A `distinct` or a `conflict` does not fit when one of the two entries is not active. So no active entry gets a label with an ended one. A label from before the end stays, and the gauge of open conflicts still counts it.
- **A `merge`.** No step applies one. The step that will do this must compare both entries with those that the curator read.

## The purge

The scan gives the names of the keys, and one pipeline of `TYPE` reads all types. That is one more round trip for each prefix and none for each key. The log line names the key only when it is the pending key of a scope that the service holds. The store user of the endpoint can choose each other name, so such a name can be a text.

The purge leaves the key where it is. It can hold a copy of the purged text, but no reader gives it: each reader of the pending hashes fails on it with `BrainStoreError`.

## The length of a source

2,048 characters is a common limit for a web address. On 2026-12-27 the live store held no durable entry, so the limit refuses none.

The rule is `schema`, as for the title and the body. A client keeps a record with this answer and sends it again only with another rev or to a newer server. So the memory push leaves a longer link out, as it does with an address that cannot be read.

## Limits

- A key of another type under the exact name of a pending hash still stops the reads, the gauges and the accept step of its scope with `BrainStoreError`. The store user of the endpoint can make one, and it can also delete the hash.
- The rev of a text with no note still does not cover its title. A new title alone needs a new body, as before.
- The order holds only while no run comes between the read of the curator and its verdict. The daily review calls the accept step after each verdict (#11742). So it reads each entry again directly before its verdict, and compares the rev and the fields that the model read (#11863). A text that waits at that moment comes after the verdict by the order here.
- The refusal after a tombstone holds for one run. When this run ends early, a `restore` or an `update` of the curator from before the end brings the note back as a private entry. No step of the curator sends one.
- The plan reads one scope and writes nothing. It accepts a second tombstone of one entry, which the run refuses. It refuses an `update` of an entry in another scope, which the run accepts. It does not count the room that an earlier proposal of the same run takes.

## Rejected alternatives

- **Keep the names of the written entries, and refuse a verdict on one of them.** The list ends with its run. After a run that ends early, the next one finds the judged rev and applies the verdict to the title that nobody read.
- **Let the rev of each text cover its title.** Each stored entry with no note would then get a new rev at the next push of the same text, and lose its review.
- **Refuse a record whose rev is not the one of its text.** A record of an older release with another rule would be lost.
- **`SCAN` with `TYPE hash`.** It needs no second round trip, but the purge would not say that it passed over a key.
