#!/usr/bin/env python3
# run.py — the command-line entry point for the Codora language
#
# Usage:
#   python3 run.py yourfile.cd              # tree-walking interpreter (default)
#   python3 run.py --vm yourfile.cd          # bytecode VM (see ROADMAP.md Phase 1)
#   python3 run.py --vm --jit yourfile.cd    # bytecode VM + hot-function JIT-lite
#   python3 run.py --dis yourfile.cd         # print bytecode disassembly instead of running

import sys
import os

# Make sure we can import lexer/parser/interpreter from src/, regardless
# of which folder the user runs this from.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from lexer import Lexer
from codora_parser import Parser
from interpreter import Interpreter


def run_file_interpreter(path):
    with open(path, "r", encoding="utf-8") as f:
        source = f.read()
    tokens = Lexer(source).tokenize()
    ast = Parser(tokens).parse()
    interpreter = Interpreter()
    interpreter.run(ast)


def run_file_vm(path, use_jit=False, show_dis=False):
    from vmcompile import compile_program
    from vm import VM, Frame, Task

    with open(path, "r", encoding="utf-8") as f:
        source = f.read()
    tokens = Lexer(source).tokenize()
    ast = Parser(tokens).parse()
    code = compile_program(ast)

    if show_dis:
        print(code.dis())
        return

    vm = VM()
    if use_jit:
        from jit import Jit
        vm.jit = Jit()

    result = vm.run_program(code)

    # If the top-level program's last expression produced an unresolved
    # Task (e.g. the file ends with `main()` where main is `async
    # func`), drive it to completion on the real event loop so
    # concurrent programs "just work" from the command line without
    # needing an explicit run_event_loop(...) call in the script.
    if isinstance(result, Task):
        vm.run_event_loop(result)


def run_file(path, use_vm=False, use_jit=False, show_dis=False):
    if not os.path.isfile(path):
        print(f"Error: file not found: {path}")
        sys.exit(1)

    if not path.endswith(".cd"):
        print("Warning: Codora files should end in .cd")

    try:
        if use_vm or show_dis:
            run_file_vm(path, use_jit=use_jit, show_dis=show_dis)
        else:
            run_file_interpreter(path)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


def main():
    args = sys.argv[1:]
    use_vm = "--vm" in args
    use_jit = "--jit" in args
    show_dis = "--dis" in args
    files = [a for a in args if not a.startswith("--")]

    if not files:
        print("Codora — usage: python3 run.py [--vm] [--jit] [--dis] <file.cd>")
        sys.exit(1)

    run_file(files[0], use_vm=use_vm, use_jit=use_jit, show_dis=show_dis)


if __name__ == "__main__":
    main()

