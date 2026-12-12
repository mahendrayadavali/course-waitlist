"""Tiny walkthrough: python3 demo.py"""
from waitlist import OfferingService

svc = OfferingService("CS201-2026S", capacity=2, prerequisites=["CS101"])
for name, done in [("ana", ["CS101"]), ("ben", ["CS101"]), ("cy", ["CS101"]),
                   ("di", ["CS101"]), ("eve", [])]:
    svc.set_transcript(name, done)

for who in ["ana", "ben", "cy", "di", "eve", "ana"]:
    r = svc.enroll(who)
    print(f"enroll {who:4} -> {r.status.value:18} {r.message} pos={r.position}")
r = svc.drop("ana");  print("drop ana  ->", r.status.value, "promoted:", r.promoted)
r = svc.drop("ana");  print("drop ana  ->", r.status.value)
print(svc.snapshot())
