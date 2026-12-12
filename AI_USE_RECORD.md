# AI Prompt and Use Record

AI tool: Claude (Sonnet 5.5) in an agentic session. No credentials, secrets or
personal data were included in any prompt.

> **Candidate to complete before submitting:** the "Candidate review" column and
> section below are deliberately blank. The AI cannot attest to your independent
> review; fill in what *you* checked, changed or rejected.

## Prompt log

| # | Prompt (summary) | AI response (summary) | Disposition | Informed |
|---|---|---|---|---|
| 1 | Pasted the full assessment brief ("Focused AI-Assisted Engineering Assessment: Course Waitlist") with no starter project. | Chose the brief's fallback (in-memory Python service, stdlib only, no UI). Proposed: one lock-guarded `OfferingService`; prerequisite = all listed courses completed; **skip-and-retain** for ineligible waiters; 20 unittest tests; DESIGN/README/AI record. | **Accepted** overall plan; see decisions below | everything |
| 1a | (same turn) Policy choice for ineligible learner at queue front | AI considered (A) skip-and-retain, (B) skip-and-remove, (C) block the queue. | **Accepted A**; B rejected (silently deletes a place over a fixable data issue); C rejected (one learner starves all others) | `_promote_locked`, DESIGN.md |
| 1b | Ineligible learners at request time | AI chose to reject with NOT_ELIGIBLE rather than waitlist them. | **Accepted** (simpler; consistent with criterion 4) | `enroll` |
| 1c | Concurrency approach | AI considered asyncio, per-learner locks, SQLite. Chose one `threading.Lock` per offering. | Lock **accepted**; asyncio/SQLite **rejected** (out of scope; brief forbids a new DB) | `service.py` |
| 1d | First draft of `set_transcript` return value | Draft returned a convoluted conditional `Result` reusing ENROLLED/NOT_REGISTERED statuses. | **Edited** by AI after self-review: added `TRANSCRIPT_UPDATED` status | `Status`, `set_transcript` |
| 1e | Test run of `demo.py` with `python -I` | Failed with `ModuleNotFoundError` (`-I` drops cwd from path). | **Edited**: README uses plain `python3 demo.py`; `-I` only for unittest | README |
| 1f | Self-review of the finished code against the brief's acceptance criteria | Found (a) `set_transcript(None)` raised `TypeError` and a bare string was split into letters, against the "never raise" rule; (b) `check_invariants` re-checked eligibility of enrolled learners, contradicting DESIGN.md. | **Edited**: `set_transcript` now rejects malformed input with INVALID_REQUEST before any state change; the enrolled-eligibility assertion was removed. Two tests added (`TranscriptInputTests`). README run commands corrected to `python` (Windows) with a `python3` note for macOS/Linux. | `service.py`, `tests/test_service.py`, README |

## Verification evidence
- `python -m unittest -v` → **22 tests, OK** (capacity available/full, duplicate
  enroll, duplicate waitlist, FIFO promotion, prerequisite failure, skip-and-retain,
  invalid ids, repeated/invalid drops, malformed transcripts, enrolled learner losing
  a prerequisite, 3 concurrency tests).
- **Mutation checks** (break the code, confirm tests fail):
  | Mutation | Result |
  |---|---|
  | LIFO instead of FIFO promotion | caught (4 failures) |
  | Remove capacity check in `enroll` | caught (10 failures) |
  | Promote without eligibility check | caught (2 failures) |
  | Remove lock + 1 ms race window | caught (1 failure) |
  | Repeated drop also calls promote | **survived — equivalent mutant**: promote is a no-op when invariants hold, so behaviour is identical |
- Honest caveat: the lock-removal mutation was only caught after adding an
  artificial delay; the concurrency tests are a smoke test under the GIL.
- `demo.py` output reviewed by hand against the documented policy.

## Candidate review (to be completed by you)
- [ ] I read `service.py` end to end and can explain why each public method is atomic.
- [ ] I agree with (or changed) the skip-and-retain policy and the "reject
      ineligible at request time" rule: ________
- [ ] Things I changed/rejected from the AI output: ________
- [ ] Extra checks I ran myself (e.g. new tests, mutations): ________
