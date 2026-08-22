#!/usr/bin/env python3
# tests/test_sandbox.py — capability-based sandbox smoke tests.
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from lexer import Lexer
from codora_parser import Parser
from interpreter import Interpreter
from vmcompile import compile_program
from vm import VM
from sandbox import Capabilities, SandboxError


def run_interp(src, caps):
    ast = Parser(Lexer(src).tokenize()).parse()
    Interpreter(capabilities=caps).run(ast)


def run_vm(src, caps):
    ast = Parser(Lexer(src).tokenize()).parse()
    VM(capabilities=caps).run_program(compile_program(ast))


def expect_denied(run_fn, label):
    caps = Capabilities.none()
    try:
        run_fn('write_file("/tmp/codora_sandbox_should_not_exist.txt", "x")', caps)
    except SandboxError:
        print(f"OK ({label}): denied write with no capabilities, as expected")
        return True
    except Exception as e:
        print(f"FAILED ({label}): wrong exception type: {e}")
        return False
    print(f"FAILED ({label}): write was NOT denied — sandbox is not enforcing")
    return False


def expect_allowed(run_fn, label):
    caps = Capabilities.restricted(write_paths=["/tmp"])
    try:
        run_fn('write_file("/tmp/codora_sandbox_allowed.txt", "ok")', caps)
    except Exception as e:
        print(f"FAILED ({label}): should have been allowed, got: {e}")
        return False
    print(f"OK ({label}): allowed write to a granted path")
    return True


def main():
    results = [
        expect_denied(run_interp, "interpreter"),
        expect_denied(run_vm, "vm"),
        expect_allowed(run_interp, "interpreter"),
        expect_allowed(run_vm, "vm"),
    ]
    if all(results):
        print("\nAll sandbox tests passed.")
    else:
        print("\nSome sandbox tests FAILED.")
        sys.exit(1)


if __name__ == "__main__":
    main()
