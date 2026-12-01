#!/usr/bin/env python3
"""Check timehelp.daylight_savings_check against the real Pacific time zone rules.

Runs on a desktop Python (3.9+, standard library only), not on the Pico. For every hour from
2024 through 2030 it computes the true Pacific local time with zoneinfo, feeds that local time
to daylight_savings_check as the 8-tuple the clock uses, and compares the answer with the truth.

    python3 development/test_timehelp.py                       # tests deploy/timehelp.py
    python3 development/test_timehelp.py path/to/timehelp.py   # tests another copy, e.g. from git show

Exit status is 0 when every hour is right. The 1 am hour on fall-back night happens twice in
local time, so no function of local time alone can decide it; that hour is skipped.
"""
import calendar
import datetime as dt
import importlib.util
import sys
import types
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")
FIRST_YEAR, LAST_YEAR = 2024, 2030


def load_timehelp(path):
    """Import a timehelp.py with a stand-in for MicroPython's time.mktime.

    MicroPython's mktime takes the clock's 8-tuple and, with no time zone on the Pico, treats it
    as UTC. CPython's wants a 9-tuple in the host's zone, so timehelp's day_of_week would break
    without this shim.
    """
    spec = importlib.util.spec_from_file_location("timehelp_under_test", path)
    module = importlib.util.module_from_spec(spec)
    fake_time = types.ModuleType("time")
    fake_time.mktime = lambda t: calendar.timegm(tuple(t[:6]) + (0, 0, 0))
    fake_time.localtime = lambda secs: dt.datetime.fromtimestamp(secs, dt.timezone.utc).timetuple()[:8]
    saved = sys.modules.get("time")
    sys.modules["time"] = fake_time
    try:
        spec.loader.exec_module(module)
    finally:
        if saved is not None:
            sys.modules["time"] = saved
    return module


def check(path):
    th = load_timehelp(path)
    wrong = {}  # date -> list of hours that were wrong
    t = dt.datetime(FIRST_YEAR, 1, 1, tzinfo=dt.timezone.utc)
    end = dt.datetime(LAST_YEAR + 1, 1, 1, tzinfo=dt.timezone.utc)
    while t < end:
        local = t.astimezone(PACIFIC)
        truth = bool(local.dst())
        # Fall-back night: local 1:xx exists twice; skip the hour the function cannot decide.
        if local.fold or (local.month == 11 and local.hour == 1 and (local + dt.timedelta(hours=1)).dst() != local.dst()):
            t += dt.timedelta(hours=1)
            continue
        answer = th.daylight_savings_check((local.year, local.month, local.day, local.hour, local.minute, 0, 0, 0))
        if bool(answer) != truth:
            wrong.setdefault(local.date(), []).append(local.hour)
        t += dt.timedelta(hours=1)
    return wrong


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "deploy/timehelp.py"
    wrong = check(path)
    hours = sum(len(h) for h in wrong.values())
    if not wrong:
        print(f"{path}: correct for every hour {FIRST_YEAR}-{LAST_YEAR}")
        return 0
    print(f"{path}: wrong on {len(wrong)} days ({hours} hours) in {FIRST_YEAR}-{LAST_YEAR}")
    for day in sorted(wrong):
        h = wrong[day]
        span = f"{h[0]:02d}:00-{h[-1]:02d}:59" if len(h) > 1 else f"{h[0]:02d}:00-{h[0]:02d}:59"
        print(f"  {day} {day.strftime('%a')}  {span}  ({len(h)} h)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
