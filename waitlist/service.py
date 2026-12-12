"""Enrollment, drop and FIFO waitlist promotion for ONE course offering.

All state lives in memory and every public operation runs under one lock, so
each operation is atomic with respect to capacity, enrollment and the waitlist.
See DESIGN.md for the invariants and policy decisions.
"""
from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass
from enum import Enum
from typing import Iterable, Optional


class Status(str, Enum):
    # enroll()
    ENROLLED = "ENROLLED"
    WAITLISTED = "WAITLISTED"
    ALREADY_ENROLLED = "ALREADY_ENROLLED"
    ALREADY_WAITLISTED = "ALREADY_WAITLISTED"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"
    # drop()
    DROPPED = "DROPPED"
    REMOVED_FROM_WAITLIST = "REMOVED_FROM_WAITLIST"
    NOT_REGISTERED = "NOT_REGISTERED"
    # set_transcript()
    TRANSCRIPT_UPDATED = "TRANSCRIPT_UPDATED"
    # any
    INVALID_REQUEST = "INVALID_REQUEST"


@dataclass(frozen=True)
class Result:
    status: Status
    learner_id: Optional[str]
    message: str = ""
    # Learners promoted from the waitlist as a side effect, in promotion order.
    promoted: tuple = ()
    # 1-based waitlist position, set for WAITLISTED / ALREADY_WAITLISTED.
    position: Optional[int] = None


@dataclass(frozen=True)
class Snapshot:
    capacity: int
    enrolled: tuple
    waitlist: tuple  # FIFO order, front first

    @property
    def seats_available(self) -> int:
        return self.capacity - len(self.enrolled)


class OfferingService:
    """One course offering.

    Prerequisite rule: a learner is eligible iff the learner is known and every
    course in `prerequisites` is in the learner's completed-course set.

    Waitlist policy (SKIP-AND-RETAIN): when promoting, the waitlist is scanned
    front to back and the first *eligible* learner gets the seat. Ineligible
    learners passed over keep their original position and stay waiting. Learners
    who are ineligible at request time are rejected and never join the waitlist.
    """

    def __init__(self, offering_id: str, capacity: int,
                 prerequisites: Iterable[str] = ()):
        if not isinstance(capacity, int) or isinstance(capacity, bool) or capacity < 1:
            raise ValueError("capacity must be an integer >= 1")
        self.offering_id = offering_id
        self.capacity = capacity
        self.prerequisites = frozenset(prerequisites)
        self._lock = threading.Lock()
        self._completed: dict[str, frozenset] = {}
        self._enrolled: "OrderedDict[str, None]" = OrderedDict()
        self._waitlist: "OrderedDict[str, None]" = OrderedDict()

    # ---- learner records (the stand-in for the starter's data model) -------
    def set_transcript(self, learner_id: str, completed: Iterable[str] = ()) -> Result:
        """Create/replace a learner's completed courses.

        A learner gaining a prerequisite may unblock a seat, so this re-runs
        promotion and reports who (if anyone) was promoted.
        """
        if not self._valid_id(learner_id):
            return self._invalid(learner_id)
        courses = self._valid_courses(completed)
        if courses is None:
            return Result(Status.INVALID_REQUEST, learner_id,
                          "completed must be an iterable of non-empty course codes")
        with self._lock:
            self._completed[learner_id] = courses
            promoted = self._promote_locked()
        return Result(Status.TRANSCRIPT_UPDATED, learner_id, "transcript updated",
                      tuple(promoted))

    # ---- public operations --------------------------------------------------
    def enroll(self, learner_id: str) -> Result:
        if not self._valid_id(learner_id):
            return self._invalid(learner_id)
        with self._lock:
            if learner_id not in self._completed:
                return Result(Status.INVALID_REQUEST, learner_id, "unknown learner")
            if learner_id in self._enrolled:
                return Result(Status.ALREADY_ENROLLED, learner_id, "already enrolled")
            if learner_id in self._waitlist:
                return Result(Status.ALREADY_WAITLISTED, learner_id, "already on waitlist",
                              position=self._position(learner_id))
            if not self._eligible(learner_id):
                return Result(Status.NOT_ELIGIBLE, learner_id, "prerequisites not met")
            # Anyone already waiting (and now eligible) is ahead of a newcomer.
            self._promote_locked()
            if len(self._enrolled) < self.capacity:
                self._enrolled[learner_id] = None
                return Result(Status.ENROLLED, learner_id, "enrolled")
            self._waitlist[learner_id] = None
            return Result(Status.WAITLISTED, learner_id, "course full; added to waitlist",
                          position=self._position(learner_id))

    def drop(self, learner_id: str) -> Result:
        if not self._valid_id(learner_id):
            return self._invalid(learner_id)
        with self._lock:
            if learner_id in self._enrolled:
                del self._enrolled[learner_id]
                promoted = self._promote_locked()
                return Result(Status.DROPPED, learner_id, "dropped", tuple(promoted))
            if learner_id in self._waitlist:
                del self._waitlist[learner_id]
                return Result(Status.REMOVED_FROM_WAITLIST, learner_id,
                              "removed from waitlist")
            return Result(Status.NOT_REGISTERED, learner_id,
                          "learner is not enrolled or waitlisted")

    def snapshot(self) -> Snapshot:
        with self._lock:
            return Snapshot(self.capacity, tuple(self._enrolled), tuple(self._waitlist))

    def check_invariants(self) -> None:
        """Raise AssertionError if any documented invariant is violated."""
        with self._lock:
            enrolled, waiting = set(self._enrolled), set(self._waitlist)
            assert len(self._enrolled) <= self.capacity, "over capacity"
            assert not (enrolled & waiting), "learner both enrolled and waitlisted"
            # Eligibility is checked when a learner enrolls, not re-checked later
            # (DESIGN.md), so a transcript change must not fail this assertion.
            if len(self._enrolled) < self.capacity:
                assert not any(self._eligible(l) for l in self._waitlist), \
                    "free seat while an eligible learner waits"

    # ---- internals (call with the lock held) --------------------------------
    def _promote_locked(self) -> list:
        promoted = []
        for learner_id in list(self._waitlist):  # FIFO order
            if len(self._enrolled) >= self.capacity:
                break
            if self._eligible(learner_id):
                del self._waitlist[learner_id]
                self._enrolled[learner_id] = None
                promoted.append(learner_id)
        return promoted

    def _eligible(self, learner_id: str) -> bool:
        completed = self._completed.get(learner_id)
        return completed is not None and self.prerequisites <= completed

    def _position(self, learner_id: str) -> int:
        return list(self._waitlist).index(learner_id) + 1

    @staticmethod
    def _valid_courses(completed) -> Optional[frozenset]:
        # A bare string is iterable, so it must be rejected explicitly or
        # "CS101" would silently become {"C", "S", "1", "0"}.
        if isinstance(completed, (str, bytes)) or completed is None:
            return None
        try:
            items = list(completed)
        except TypeError:
            return None
        if not all(isinstance(c, str) and c.strip() for c in items):
            return None
        return frozenset(items)

    @staticmethod
    def _valid_id(learner_id) -> bool:
        return isinstance(learner_id, str) and bool(learner_id.strip())

    @staticmethod
    def _invalid(learner_id) -> Result:
        return Result(Status.INVALID_REQUEST,
                      learner_id if isinstance(learner_id, str) else None,
                      "learner_id must be a non-empty string")
