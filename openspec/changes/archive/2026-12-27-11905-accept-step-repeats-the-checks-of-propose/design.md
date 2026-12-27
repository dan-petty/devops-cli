# Design

## The request, and not the record, is checked

`check_record` makes the `Caller`, the `Note` and the `ProposalRequest` again from a waiting record and gives them to `check_request` of `brain_store`. So `propose` and the accept step have one list of limits, and a new limit of `propose` holds for both. A record that no request can give, such as a security class with no note, is refused with the rule `schema`.

## Refused or damaged

A value that `propose` refuses with a rule gives a refusal: the kind, the title, the body, the count of the sources, the identifier, the rights and the gate. The pending field goes, and the counter adds one to `refused_gate`, as for a text that the gate refuses again.

A value that `propose` cannot write gives a damaged record: an id, a rev, a mark or a name of `provenance` with another form, a new name in `provenance`, or an author that is not the client. `propose` makes each of them itself, so no rule of it names them. The record stays, and the log names the field. Half of a surrogate pair is damage too, although `propose` has a rule for it now: no reader can print a record with one, so each reader leaves it out. A time is damage when it holds a character other than printable ASCII: Python takes each character between the date and the time, and the readers and the writer use the raw text. This also covers an older accept step beside a newer endpoint: a new harness or a new name waits for the release that knows it, and is not deleted.

## What the accept step does not repeat

- **Deny, dedupe and caps.** They depend on the store at the time of the write. The writer has the caps of the entries.
- **The rule `source`.** A release before #11851 took a web address that cannot be read, and the accept step gives its link `checked` false.
- **The id and the rev.** Their form is checked and not their hash. The rev of a note got another rule while records waited, and the review of #11863 gives a job record the rev of the text that stays.

## Marks

The record keeps no trace of `private_source`, so the gate of the accept step can find less than the one of `propose`. It adds a mark and takes none.

## Limits

- `propose` has no limit for the length of one source, so the accept step has none.
- An op that the step does not decide (`merge` and the feedback ops of a workstation) waits as before when it passes the checks. A field of `propose` ends there after 45 days, and one of a direct write never ends.

## Rejected alternatives

- **Give the gate all texts of the record.** It finds a secret and not a text that is no name, and `marks` with a wrong name would still change what a reader shows.
- **Compare the record with the one that `propose` would write.** It refuses each record of an older release whose rev has another rule.
- **Refuse the damaged records too.** A newer endpoint beside an older daily run would lose its proposals.
