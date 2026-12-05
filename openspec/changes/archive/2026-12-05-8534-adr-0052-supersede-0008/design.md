# Design

## Decisions

- **Write again, do not amend.** The alternatives check does not read a superseded record, so ADR 0052 writes each rule and each rejected option of ADR 0008 that stays in force. Each tool that ADR 0008 rejects stays rejected: ADR 0052 rejects DBOS Transact, RQ, Temporal, Hatchet, Celery, Dramatiq, Taskiq, Prefect, Restate, Inngest, Huey, SAQ, arq and APScheduler 4, and ADR 0049 rejects Argo Events.
- **Values go to the environment.** The versions, the digests, the replicas and the resources are in dan-petty/homelab. The record holds the rules only, so a bump of the chart needs no new record.
- **Synthetic numbers from 9001.** The tests that replay a decision with a fixture record used number 8. A superseded number fails the citation test, and a number of a real record moves at the next supersede. A number from 9001 up is not a record.
- **No Status History section in ADR 0052.** `docs/adr/README.md` does not list the form `Supersedes ADR NNNN (#N).`, and the records 0053 to 0055 have no such line.
- **The cap stays.** The margin is 1178 tokens, and the rule asks for 1,000.

## Rejected alternatives

- **Amend ADR 0008 with a new Status History line.** The README says to supersede a record whose body contradicts the code, and the body of ADR 0008 has 4 such lines already.
- **Keep the number 8 in the synthetic records and skip them in the invariant.** The invariant skips only fixtures that write records with arbitrary numbers, and a number of a real record would move at each supersede. The 10 lines that it finds today show the cost.
- **Raise the cap.** The margin after the change is 1178 tokens, so a raise buys nothing.
