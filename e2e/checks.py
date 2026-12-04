"""Shared pass/fail recording for the e2e suites.

`check` records a boolean condition. `check_ui` records the outcome of a Playwright `expect(...)`
assertion: the assertion runs inside the check, so a failed expectation is recorded as FAIL with
its message instead of being reported as a pass.
"""
import sys
from typing import Callable

results: list[tuple[str, bool]] = []


def check(name: str, cond: object, info: str = "") -> bool:
    ok = bool(cond)
    results.append((name, ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {info}")
    return ok


def check_ui(name: str, assertion: Callable[[], object]) -> bool:
    try:
        assertion()
    except AssertionError as exc:  # Playwright raises AssertionError when expect() times out
        return check(name, False, str(exc).splitlines()[0][:200])
    return check(name, True)


def finish(label: str) -> None:
    passed = sum(ok for _, ok in results)
    print(f"\n{passed}/{len(results)} {label} passed")
    sys.exit(0 if passed == len(results) else 1)
