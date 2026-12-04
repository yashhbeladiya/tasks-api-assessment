"""Read one or more JUnit XML reports and print quality metrics as Markdown.

Usage: python tools/summarize.py reports/junit-run*.xml

Per run: tests, passed, failed, errors, skipped, wall time.
Across runs: tests whose result changed between runs (flaky), and the slowest tests.
"""
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict


def outcome(case):
    for tag in ("failure", "error", "skipped"):
        if case.find(tag) is not None:
            return tag
    return "passed"


def main(paths):
    results = defaultdict(list)   # test name -> outcome per run
    durations = defaultdict(list)
    print("## Test run metrics\n")
    print("| Run | Tests | Passed | Failed | Errors | Skipped | Time (s) |")
    print("|---|---|---|---|---|---|---|")
    for run, path in enumerate(paths, start=1):
        suite = ET.parse(path).getroot()
        suite = suite.find("testsuite") if suite.tag == "testsuites" else suite
        counts = defaultdict(int)
        for case in suite.iter("testcase"):
            name = f"{case.get('classname')}::{case.get('name')}"
            result = outcome(case)
            counts[result] += 1
            results[name].append(result)
            durations[name].append(float(case.get("time", 0)))
        total = sum(counts.values())
        print(f"| {run} | {total} | {counts['passed']} | {counts['failure']} | {counts['error']} "
              f"| {counts['skipped']} | {float(suite.get('time', 0)):.2f} |")

    flaky = [name for name, outs in results.items() if len(set(outs)) > 1]
    always_failing = [name for name, outs in results.items() if set(outs) <= {"failure", "error"}]
    print(f"\n**Flaky tests** (result changed between runs): {len(flaky)}")
    for name in flaky:
        print(f"- {name}: {results[name]}")
    print(f"\n**Failing in every run:** {len(always_failing)}")
    for name in always_failing:
        print(f"- {name}")

    print("\n**Slowest tests** (average over runs):\n")
    average = {name: sum(times) / len(times) for name, times in durations.items()}
    for name, seconds in sorted(average.items(), key=lambda item: -item[1])[:5]:
        print(f"- {seconds * 1000:.1f} ms  {name}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: summarize.py report.xml [report.xml ...]")
    main(sys.argv[1:])
