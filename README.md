# Course Waitlist — one offering: enroll, drop, FIFO promotion

No starter project was supplied, so this is the allowed fallback: a small
in-process Python service with an in-memory store. Python 3.10+, standard
library only (nothing to install).

## Run
```bash
cd course-waitlist
python demo.py                     # short scenario printed to the console
python -m unittest -v              # all tests (incl. 3 concurrency tests)
python -m unittest tests.test_service.ConcurrencyTests -v    # concurrency only
```

On macOS/Linux, use `python3` in place of `python`.

## Layout
- `waitlist/service.py` – `OfferingService` (enroll, drop, set_transcript, snapshot, check_invariants)
- `tests/test_service.py` – acceptance-criteria tests
- `DESIGN.md` – boundary, invariants, policy, concurrency, assumptions
- `AI_USE_RECORD.md` – prompts, accept/edit/reject log, verification evidence

## Limitations / follow-up risks (within scope)
- **In-memory only**: state is lost on restart; the lock only protects a single
  process. A real deployment needs a DB transaction (e.g. `SELECT … FOR UPDATE`
  on the offering row, or a unique constraint on `(offering, learner)` plus an
  atomic capacity check) — the invariants in DESIGN.md carry over unchanged.
- **Eligibility is evaluated only at request time and when a transcript changes
  or a seat opens.** An already-enrolled learner is never re-validated or
  evicted if their transcript later changes.
- **Skip-and-retain can leave a seat empty** if every waiter is ineligible; the
  seat then goes to the next eligible enroll/transcript update.
- **Unbounded waitlist**, and O(n) scan on promotion and for position lookup;
  fine for one offering, not tuned for very large queues.
- **Prerequisite rule is simple** (all listed courses completed); no grades,
  co-requisites, or waivers. Learner records are a stand-in for a real data model.
- **Concurrency tests rely on thread scheduling** (barrier-started threads); they
  caught a lock-removal mutation only when a 1 ms delay widened the race window,
  so under CPython's GIL they are a smoke test, not a proof.
