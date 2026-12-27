# Design

## Context

`brain_review` asks for the cases in the order of the classes. In a class a hash of the date and the ids gives the order, so the next run knows nothing of the last one.

## Decisions

### D1. The state is a field of the run record

Each run writes the hash `roadmap:v1:brain-run:<owner>/<name>:review` at its end, in mode `plan` too. The new field `failed` holds the ids of the failed cases, the oldest try first. So the change needs no new key, no new rule of the store users and no new TTL.

Mode `plan` changes no entry, so a mark on the entry cannot hold the state. A topic is no entry, and a pair is two.

Each record holds the failed cases of all scopes, because the owner scope has no run record and one run judges all scopes. The id of a case is a hash of its class, its scope, its ids and its revs, so it tells a reader nothing.

The store lets two users write a run record: `brain`, the user of the daily run, and `router`, the user of the Service pod, whose code does not write it. No user of an agent can. A wrong field changes only the order of the cases, because each verdict still needs its own reply.

### D2. A failed try is each call with no valid reply

A broken reply, a reply about another case, a timeout and a model that does not answer are failed tries. The last one ends the run, so one entry that makes the provider refuse the request would stop each run at the same place. When the model is down for all cases, one case a day gets the mark, and it loses only its place in the queue.

A valid reply that gives no verdict, such as `unclear`, is no failed try, because it costs its real price. A case that gets no call, such as a text above the token limit, costs nothing.

### D3. The last round takes turns

The failed cases of all classes are the last round of a run. In the order of the classes, 3 entries that never get a valid reply would keep each failed due entry away for good. With the oldest try first, each failed case gets its turn.

### D4. Ids of cases that are gone go out

A run keeps an id only when its case waits. A new text gives a new id, and an entry that ended is no case. So the field cannot grow past the cases that wait.

### D5. A class ends after its first failed try of a run

A case has no mark before its first call. So 30 new entries with no valid reply on one day used up 10 days, and with 3 new ones each day the due entry and the topic got no call in 20 days. That is the fault of this change again.

Now a class ends after its first failed try of a run. Its other cases come after the last class, and the failed cases of earlier runs come after them. These two rounds have no such end, because no class waits behind them. A run has room for 3 failed calls, so the three first classes with a new broken case get one call each.

**A day of timeouts** ends each class after one try. It makes 3 calls and costs 0.097 USD, as before, but these calls go to 3 classes and not to one. **A model that does not answer** ends the run after one call and 0.032 USD, as before. No case is lost: each case that had a call comes last on the next day, and each other case keeps its place. After 4 such days, the first day with a working model judged all 12 cases of the measure.

The rest of a class gets the slots, the requests and the spend that the classes leave, and not the slots of its own class. So on a day when the later classes fill all slots, the rest waits for the next day. The order of a class changes each day, so the same case is not always behind.

## Measures

A script in place of the model, over 10 start dates. A valid reply costs 0.002 USD.

| Case | Entry | Without D5 | With D5 |
| :--- | :--- | :--- | :--- |
| 30 new broken entries on day 1 | due entry, topic | day 11 | day 1 |
| | good entry that waits, mode `plan` | day 3 to 10 | day 4 to 15 |
| | good entry that waits, mode `on` | day 3 to 10 | day 2 to 10 |
| 3 new broken entries each day, 20 days | due entry, topic | no call | day 1 |
| | good entry that waits, mode `plan` | day 1 to 3 | day 1 to 9 |
| | good entry that waits, mode `on` | day 1 to 3 | day 1 to 3 |

In mode `plan` the good entry waits longer, because the due entry and the topic get a valid reply on each day. Then the cap has room for 2 failed calls, not 3.

## Rejected alternatives

- **A key for each failed case.** It needs a TTL and a delete of its own, and the run record gives both.
- **A pause of some days for a failed case.** A day with no other case could then not use its free spend.
- **A share of the cap for each class.** An equal share of 5 classes is 0.02 USD, which is less than the worst cost of one call.

## Risks

- Three classes that each get a new broken case on one day use up that day, so the classes after them get no call. The run line shows it in `failed` and `stopped_by`.
- Each entry with no valid reply takes one call before the failed ones, one time for each of its texts. So a good entry behind many new broken ones waits some days, as the table shows. In mode `plan`, 3 or more new broken entries each day are more than a day can ask for, so the number of entries with no call grows while that lasts. The run line shows it in `waiting`.
- In mode `plan` each judged case waits again on the next day and comes before the failed ones. So a failed case gets its second try only when the calls of the other cases leave slots and spend.
- A run that loses the store before its end writes no record, so its failed tries count as none.
