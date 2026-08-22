#!/usr/bin/env python3
# tests/test_compiler.py
#
# Compiles every example .cd file to JavaScript and runs it with
# Node.js, checking it doesn't crash. Requires `node` on PATH.
# (This is separate from test_examples.py, which tests the Python
# interpreter path.)

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES_DIR = ROOT / "examples"
SRC_DIR = ROOT / "src"


def compile_example(codora_path):
    sys.path.insert(0, str(SRC_DIR))
    from lexer import Lexer
    from codora_parser import Parser
    from compiler import compile_to_js

    source = codora_path.read_text(encoding="utf-8")
    tokens = Lexer(source).tokenize()
    ast = Parser(tokens).parse()
    return compile_to_js(ast)


def main():
    node_check = subprocess.run(["node", "--version"], capture_output=True, text=True)
    if node_check.returncode != 0:
        print("Node.js not found — skipping compiler tests.")
        sys.exit(0)

    example_files = sorted(EXAMPLES_DIR.glob("*.cd"))
    failures = []

    for example in example_files:
        # File I/O examples can't run in a browser/Node sandbox in the
        # same way (no filesystem access by default) — skip those here.
        if example.name in ("files.cd", "sandbox_demo.cd"):
            continue

        print(f"Compiling {example.name} ...")
        try:
            js = compile_example(example)
        except Exception as e:
            print(f"  COMPILE FAILED: {e}")
            failures.append(example.name)
            continue

        js_path = example.with_suffix(".js")
        js_path.write_text(js, encoding="utf-8")

        result = subprocess.run(
            ["node", str(js_path)], capture_output=True, text=True
        )
        js_path.unlink()  # clean up

        if result.returncode != 0:
            print(f"  NODE RUN FAILED (exit {result.returncode})")
            print(result.stderr)
            failures.append(example.name)
        else:
            print("  OK")

    print()
    if failures:
        print(f"{len(failures)} example(s) failed to compile/run: {', '.join(failures)}")
        sys.exit(1)

    print(f"All {len(example_files) - 1} compiled example(s) ran successfully in Node.")


if __name__ == "__main__":
    main()
