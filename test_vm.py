#!/usr/bin/env python3
# tests/test_vm.py
#
# Runs every .cd file in examples/ through the bytecode VM
# (--vm) and fails the build if any of them raise or exit non-zero.
# Complements test_examples.py (tree-walker) and test_compiler.py (JS).

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES_DIR = ROOT / "examples"
RUN_PY = ROOT / "run.py"


def main():
    example_files = sorted(EXAMPLES_DIR.glob("*.cd"))

    if not example_files:
        print("No example .cd files found — nothing to test.")
        sys.exit(1)

    failures = []

    for example in example_files:
        print(f"Running {example.name} under --vm ...")
        result = subprocess.run(
            [sys.executable, str(RUN_PY), "--vm", str(example)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            failures.append(example.name)
            print(f"  FAILED (exit code {result.returncode})")
            print(result.stdout)
            print(result.stderr)
        else:
            print("  OK")

    print()
    if failures:
        print(f"{len(failures)} example(s) failed under --vm: {', '.join(failures)}")
        sys.exit(1)

    print(f"All {len(example_files)} example(s) ran successfully under --vm.")


if __name__ == "__main__":
    main()
