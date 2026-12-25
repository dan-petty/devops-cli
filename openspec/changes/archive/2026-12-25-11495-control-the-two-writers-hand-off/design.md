# Design

## Decisions

- **The first wait of the second writer ends the first writer.** The `clock` fixture replaces `time.sleep`, which valkey-py calls between two attempts. `after_each_sleep` runs an action at that point, so the lock has refused the second writer once before the first writer goes on. The action joins the thread of the first writer, so the next attempt gets the lock.
- **The second writer runs in the thread of the test.** Only the first writer needs a thread, because the test holds it in its `GET`.
- **The test asserts the number of waits.** A second writer that never waits had no lock to wait for.

## Rejected alternatives

- **The mark `real_sleep`.** Rejected: the test needs no real wait, and `docs/TESTING.md` asks for a fake of the clock.
- **A larger budget, or a shorter window than 0.15 s.** Rejected: the first writer still sets the number of polls, so a slower host fails again. With 0.5 s more in each writer, the old test slept for 0.70 s.
- **A shorter poll interval in `ValkeyClient.lock`.** Rejected: it changes the product for the test only.
