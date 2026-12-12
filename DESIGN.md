# Design Specification — Course Offering Waitlist

## Service boundary
One class, `OfferingService`, owns **one offering**: its capacity, prerequisite
set, enrolled learners, FIFO waitlist, and (as a stand-in for the starter's data
model) a map `learner_id -> completed courses`. No catalog, payments, identity,
frontend, multi-term logic, or database.

## API
| Call | Possible statuses |
|---|---|
| `enroll(learner_id)` | ENROLLED, WAITLISTED(position), ALREADY_ENROLLED, ALREADY_WAITLISTED(position), NOT_ELIGIBLE, INVALID_REQUEST |
| `drop(learner_id)` | DROPPED(promoted=[…]), REMOVED_FROM_WAITLIST, NOT_REGISTERED, INVALID_REQUEST |
| `set_transcript(learner_id, completed)` | TRANSCRIPT_UPDATED(promoted=[…]), INVALID_REQUEST |
| `snapshot()` / `check_invariants()` | read-only view / assertion helper used by tests |

Expected failures return a `Result`; they never raise and never mutate state.
Only construction with a bad capacity raises `ValueError`.

## Data
- `_enrolled`, `_waitlist`: insertion-ordered dicts used as ordered sets
  (O(1) membership/removal; order = FIFO).
- `_completed`: `learner_id -> frozenset(course codes)`.

## Invariants (checked by `check_invariants()` in tests)
1. `len(enrolled) <= capacity`.
2. A learner appears at most once, and never in both enrolled and waitlist.
3. Every enrolled learner satisfied the prerequisite rule when enrolled.
4. **Work-conserving:** if a seat is free, no *eligible* learner is waiting.
5. Waitlist order is arrival order and is never reordered.

## Assumptions
- **Prerequisite rule:** eligible ⇔ learner is known **and** every course in the
  offering's prerequisite set is in their completed set. Unknown learner =
  INVALID_REQUEST.
- **Ineligible at request time:** rejected (NOT_ELIGIBLE), even if seats are free;
  never added to the waitlist.
- **Ineligible at the front of the queue** (e.g. transcript corrected while
  waiting): **skip and retain.** Promotion scans front-to-back, gives the seat to
  the first eligible learner, and the skipped learner keeps their original
  position. Rationale: avoids silently deleting someone's place for a fixable
  data issue, and avoids one blocked learner starving everyone behind them.
  Applied in exactly one place (`_promote_locked`).
- **Promotion triggers:** a drop of an enrolled learner, a transcript update, and
  the start of an `enroll` (so a newly eligible waiter is always ahead of a
  newcomer).
- Dropping a *waitlisted* learner removes them from the queue (no seat effect).
  Dropping someone not registered is a no-op: NOT_REGISTERED (this also covers
  repeated drops).
- Waitlist is unbounded.

## Concurrency
Every public method takes one `threading.Lock` for its whole check-then-act
sequence, so capacity check + insert, and drop + promotion, are atomic.
Promotion happens inside the drop's critical section, so a seat is never
visible as free to another thread between drop and promotion (no queue jumping).
A single coarse lock is appropriate for one offering and keeps reasoning simple.

## Persistence / tradeoffs
In-memory by design (permitted fallback). A DB version would map the lock to a
row lock on the offering (or serializable transaction) with a unique
`(offering, learner)` constraint; the invariants and policy are unchanged.
Tradeoffs: simplicity and obviousness over throughput; O(n) scans; eligibility
not re-checked for already-enrolled learners.
