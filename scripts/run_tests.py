#!/usr/bin/env python3
"""Run the test suite split over several processes, and print only what failed.

    python3 scripts/run_tests.py                       # everything
    python3 scripts/run_tests.py test_degree test_work # some modules
    python3 scripts/run_tests.py -j 4

The same tests as `python -m unittest discover -s tests`, in a fraction of the time: most of it is spent waiting for
the disk and for Git. Each process has its own temporary folder. The number of tests that ran is checked against the
number found, so a process that dies early is a failure."""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_RULER = "=" * 70 + "\n"


def collect(modules):
    """The ids of every test in the modules, which must import without errors."""
    found = []

    def walk(suite):
        for item in suite:
            if isinstance(item, unittest.TestSuite):
                walk(item)
            elif type(item).__name__ == "_FailedTest":
                item.debug()  # raises the import error
            else:
                found.append(item.id())
    for module in modules:
        walk(unittest.defaultTestLoader.loadTestsFromName(module))
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("modules", nargs="*", help="test modules (default: all of tests/)")
    parser.add_argument("-j", "--jobs", type=int, default=min(8, os.cpu_count() or 2))
    args = parser.parse_args(argv)
    os.chdir(ROOT)
    sys.stdout.reconfigure(errors="backslashreplace")
    sys.path[:0] = [os.path.join(ROOT, "tests"), os.path.join(ROOT, "src")]
    modules = args.modules or sorted(f[:-3] for f in os.listdir("tests") if re.fullmatch(r"test_\w+\.py", f))
    tests = collect(modules)
    jobs = max(1, min(args.jobs, len(tests)))
    started, running = time.monotonic(), []
    # The tests write and read UTF-8. (The ones about the encodings of Windows take this variable away.)
    utf8 = {"PYTHONUTF8": "1"} if os.name == "nt" else {}
    with tempfile.TemporaryDirectory(prefix="nexo-tests-", ignore_cleanup_errors=True) as base:
        for n in range(jobs):
            folder = os.path.join(base, str(n))
            os.mkdir(folder)
            output = open(os.path.join(base, "{}.log".format(n)), "w+", encoding="utf-8", errors="replace")
            env = dict(os.environ, PYTHONPATH=os.pathsep.join(("tests", "src")), TMPDIR=folder, TEMP=folder, TMP=folder,
                       NEXO_CONFIG=os.path.join(folder, "no-config.toml"), **utf8)  # never the vault of whoever runs them
            running.append((output, subprocess.Popen([sys.executable, "-m", "unittest", *tests[n::jobs]],
                                                     stdout=output, stderr=output, env=env)))
        ran = skipped = 0
        ok = True
        for output, process in running:
            ok = process.wait() == 0 and ok
            output.seek(0)
            text = output.read()
            output.close()
            count = re.search(r"^Ran (\d+) tests?", text, re.M)
            ran += int(count[1]) if count else 0
            skips = re.search(r"skipped=(\d+)", text)
            skipped += int(skips[1]) if skips else 0
            if process.returncode:
                print("\n".join(text.split(_RULER)[1:]) or text[-4000:])
    ok = ok and ran == len(tests)
    print("{}: {} of {} tests ran ({} skipped) in {:.0f} s, {} processes".format(
        "OK" if ok else "FAILED", ran, len(tests), skipped, time.monotonic() - started, jobs))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
