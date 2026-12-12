import threading
import unittest

from waitlist import OfferingService, Status

PREREQ = "CS101"


def make(capacity=2, learners=("a", "b", "c", "d", "e")):
    svc = OfferingService("CS201-2026S", capacity, prerequisites=[PREREQ])
    for l in learners:
        svc.set_transcript(l, [PREREQ])
    return svc


class CapacityTests(unittest.TestCase):
    def test_enroll_when_capacity_available(self):
        svc = make()
        r = svc.enroll("a")
        self.assertEqual(r.status, Status.ENROLLED)
        self.assertEqual(svc.snapshot().enrolled, ("a",))
        self.assertEqual(svc.snapshot().seats_available, 1)

    def test_full_course_waitlists_in_order(self):
        svc = make()
        svc.enroll("a"); svc.enroll("b")
        r = svc.enroll("c")
        self.assertEqual((r.status, r.position), (Status.WAITLISTED, 1))
        self.assertEqual(svc.enroll("d").position, 2)
        snap = svc.snapshot()
        self.assertEqual(snap.enrolled, ("a", "b"))
        self.assertEqual(snap.waitlist, ("c", "d"))
        svc.check_invariants()


class DuplicateTests(unittest.TestCase):
    def test_duplicate_enroll_creates_no_second_record(self):
        svc = make()
        svc.enroll("a")
        self.assertEqual(svc.enroll("a").status, Status.ALREADY_ENROLLED)
        self.assertEqual(svc.snapshot().enrolled, ("a",))

    def test_duplicate_waitlist_request_keeps_original_position(self):
        svc = make(capacity=1)
        svc.enroll("a"); svc.enroll("b"); svc.enroll("c")
        r = svc.enroll("b")
        self.assertEqual((r.status, r.position), (Status.ALREADY_WAITLISTED, 1))
        self.assertEqual(svc.snapshot().waitlist, ("b", "c"))


class PromotionTests(unittest.TestCase):
    def test_fifo_promotion_on_drop(self):
        svc = make(capacity=1)
        for l in "abcd":
            svc.enroll(l)
        r = svc.drop("a")
        self.assertEqual((r.status, r.promoted), (Status.DROPPED, ("b",)))
        self.assertEqual(svc.snapshot().enrolled, ("b",))
        self.assertEqual(svc.snapshot().waitlist, ("c", "d"))
        self.assertEqual(svc.drop("b").promoted, ("c",))
        svc.check_invariants()

    def test_drop_with_empty_waitlist_just_frees_seat(self):
        svc = make()
        svc.enroll("a")
        r = svc.drop("a")
        self.assertEqual((r.status, r.promoted), (Status.DROPPED, ()))
        self.assertEqual(svc.snapshot().seats_available, 2)

    def test_dropping_waitlisted_learner_does_not_change_enrollment(self):
        svc = make(capacity=1)
        svc.enroll("a"); svc.enroll("b"); svc.enroll("c")
        r = svc.drop("b")
        self.assertEqual(r.status, Status.REMOVED_FROM_WAITLIST)
        self.assertEqual(svc.snapshot().enrolled, ("a",))
        self.assertEqual(svc.snapshot().waitlist, ("c",))

    def test_new_applicant_cannot_jump_queue_after_drop(self):
        svc = make(capacity=1)
        svc.enroll("a"); svc.enroll("b")
        svc.drop("a")                      # b promoted
        self.assertEqual(svc.enroll("c").status, Status.WAITLISTED)


class PrerequisiteTests(unittest.TestCase):
    def test_ineligible_learner_cannot_enroll_even_with_free_seat(self):
        svc = make()
        svc.set_transcript("x", [])
        self.assertEqual(svc.enroll("x").status, Status.NOT_ELIGIBLE)
        self.assertEqual(svc.snapshot().enrolled, ())

    def test_ineligible_learner_cannot_join_waitlist(self):
        svc = make(capacity=1)
        svc.set_transcript("x", [])
        svc.enroll("a")
        self.assertEqual(svc.enroll("x").status, Status.NOT_ELIGIBLE)
        self.assertEqual(svc.snapshot().waitlist, ())

    def test_ineligible_front_of_queue_is_skipped_but_retained(self):
        # b becomes ineligible while waiting (transcript corrected), so the
        # seat goes to c, and b keeps its place ahead of d.
        svc = make(capacity=1)
        for l in "abcd":
            svc.enroll(l)
        svc.set_transcript("b", [])        # b loses the prerequisite
        r = svc.drop("a")
        self.assertEqual(r.promoted, ("c",))
        self.assertEqual(svc.snapshot().enrolled, ("c",))
        self.assertEqual(svc.snapshot().waitlist, ("b", "d"))
        svc.check_invariants()

    def test_retained_learner_is_promoted_once_eligible_again(self):
        svc = make(capacity=1)
        for l in "abc":
            svc.enroll(l)
        svc.set_transcript("b", [])
        svc.drop("a")                      # c promoted, b retained
        svc.drop("c")                      # seat free, b still ineligible
        self.assertEqual(svc.snapshot().enrolled, ())
        r = svc.set_transcript("b", [PREREQ])
        self.assertEqual(r.promoted, ("b",))
        self.assertEqual(svc.snapshot().enrolled, ("b",))

    def test_unknown_learner_is_invalid(self):
        svc = make()
        self.assertEqual(svc.enroll("ghost").status, Status.INVALID_REQUEST)
        self.assertEqual(svc.snapshot().enrolled, ())


class InvalidAndRepeatedDropTests(unittest.TestCase):
    def test_invalid_ids(self):
        svc = make()
        for bad in (None, "", "   ", 42, ["a"]):
            self.assertEqual(svc.enroll(bad).status, Status.INVALID_REQUEST)
            self.assertEqual(svc.drop(bad).status, Status.INVALID_REQUEST)
        svc.check_invariants()
        self.assertEqual(svc.snapshot().enrolled, ())

    def test_repeated_drop_does_not_free_extra_seat_or_promote_twice(self):
        svc = make(capacity=1)
        svc.enroll("a"); svc.enroll("b"); svc.enroll("c")
        self.assertEqual(svc.drop("a").status, Status.DROPPED)
        self.assertEqual(svc.drop("a").status, Status.NOT_REGISTERED)
        snap = svc.snapshot()
        self.assertEqual((snap.enrolled, snap.waitlist), (("b",), ("c",)))
        svc.check_invariants()

    def test_drop_of_never_registered_learner(self):
        svc = make()
        self.assertEqual(svc.drop("e").status, Status.NOT_REGISTERED)

    def test_bad_capacity_rejected(self):
        for bad in (0, -1, 1.5, True, None):
            with self.assertRaises(ValueError):
                OfferingService("X", bad)


class TranscriptInputTests(unittest.TestCase):
    def test_malformed_transcript_is_rejected_without_changing_state(self):
        svc = make(capacity=1)
        svc.enroll("a")
        for bad in (None, "CS101", b"CS101", 42, ["CS101", ""], [None], [3]):
            r = svc.set_transcript("a", bad)
            self.assertEqual(r.status, Status.INVALID_REQUEST, repr(bad))
        # the earlier valid transcript is untouched, so "a" is still eligible
        self.assertEqual(svc.enroll("a").status, Status.ALREADY_ENROLLED)
        self.assertEqual(svc.set_transcript("a", [PREREQ]).status,
                         Status.TRANSCRIPT_UPDATED)
        svc.check_invariants()

    def test_enrolled_learner_losing_prerequisite_stays_enrolled(self):
        # DESIGN.md: eligibility is checked at enrollment, not re-checked later.
        svc = make(capacity=1)
        svc.enroll("a")
        self.assertEqual(svc.set_transcript("a", []).status, Status.TRANSCRIPT_UPDATED)
        self.assertEqual(svc.snapshot().enrolled, ("a",))
        svc.check_invariants()


class ConcurrencyTests(unittest.TestCase):
    def _run(self, fns):
        barrier = threading.Barrier(len(fns))
        def wrap(f):
            def go():
                barrier.wait()
                f()
            return go
        threads = [threading.Thread(target=wrap(f)) for f in fns]
        for t in threads: t.start()
        for t in threads: t.join()

    def test_concurrent_enrolls_never_exceed_capacity(self):
        ids = [f"l{i}" for i in range(60)]
        svc = make(capacity=5, learners=ids)
        self._run([lambda l=l: svc.enroll(l) for l in ids])
        snap = svc.snapshot()
        self.assertEqual(len(snap.enrolled), 5)
        self.assertEqual(len(snap.waitlist), 55)
        self.assertEqual(len(set(snap.enrolled) | set(snap.waitlist)), 60)
        svc.check_invariants()

    def test_concurrent_duplicate_requests_create_one_record(self):
        svc = make(capacity=1)
        self._run([lambda: svc.enroll("a") for _ in range(30)])
        self.assertEqual(svc.snapshot().enrolled, ("a",))
        self.assertEqual(svc.snapshot().waitlist, ())

    def test_concurrent_drops_promote_each_waiter_once(self):
        ids = [f"l{i}" for i in range(20)]
        svc = make(capacity=5, learners=ids)
        for l in ids: svc.enroll(l)
        first_five = list(svc.snapshot().enrolled)
        # every enrolled learner drops twice, concurrently
        self._run([lambda l=l: svc.drop(l) for l in first_five * 2])
        snap = svc.snapshot()
        self.assertEqual(len(snap.enrolled), 5)
        self.assertEqual(snap.enrolled, tuple(ids[5:10]))   # FIFO preserved
        self.assertEqual(snap.waitlist, tuple(ids[10:]))
        svc.check_invariants()


if __name__ == "__main__":
    unittest.main()
