"""tools/selfhost_build.build_lock() serializes the threads of one
process too.

The lock was reentrant through two module globals - a depth and the
file object - which is reentrant for ONE thread. ensure_siluc() is
reached from thread pools (tests/asan_programs.py compiles its cells
on WORKERS threads, each through ensure_siluc1()): a second thread
entered while the first was inside, took the depth to 2 without
waiting, and released a file object another thread had already closed
(`TypeError: argument must be an int, or have a fileno() method.` -
256 errors in tests/test_asan_battery.py) - and two threads rebuilt
the same binary at once, the race the lock exists for.

    python3 -m pytest tests/test_build_lock.py -q
"""

import os
import sys
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

import selfhost_build as shb  # noqa: E402


def _hammer(threads, rounds, hold):
    """threads x rounds entries into the lock, each held for `hold`
    seconds: (exceptions raised, the most holders seen inside at once)."""
    state = threading.Lock()
    errors = []
    inside = 0
    widest = 0

    def visit():
        nonlocal inside, widest
        try:
            for _ in range(rounds):
                with shb.build_lock():
                    with state:
                        inside += 1
                        widest = max(widest, inside)
                    time.sleep(hold)
                    with state:
                        inside -= 1
        except Exception as exc:  # reported by the test, not swallowed
            errors.append(repr(exc))

    workers = [threading.Thread(target=visit) for _ in range(threads)]
    for w in workers:
        w.start()
    for w in workers:
        w.join(60)
    assert not any(w.is_alive() for w in workers), "a thread never finished"
    return errors, widest


def test_threads_of_one_process_enter_one_at_a_time():
    errors, widest = _hammer(threads=8, rounds=25, hold=0.001)
    assert errors == []
    assert widest == 1, f"{widest} threads held the build lock at once"


def test_reentrant_for_the_thread_that_holds_it():
    # ensure_siluc() takes the lock, then calls ensure_converter(), which
    # takes it again
    with shb.build_lock():
        with shb.build_lock():
            assert shb._LOCK_DEPTH == 2
        assert shb._LOCK_DEPTH == 1
    assert shb._LOCK_DEPTH == 0 and shb._LOCK_FD is None


def test_a_raise_inside_leaves_nothing_held():
    try:
        with shb.build_lock():
            raise LookupError("a build that failed")
    except LookupError:
        pass
    assert shb._LOCK_DEPTH == 0 and shb._LOCK_FD is None
    # and the next taker gets it
    with shb.build_lock():
        assert shb._LOCK_DEPTH == 1
    assert shb._LOCK_DEPTH == 0 and shb._LOCK_FD is None
