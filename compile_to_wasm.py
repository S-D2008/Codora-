#!/usr/bin/env python3
# compile_to_wasm.py — compiles the numeric subset of a .cd file to
# WAT (WebAssembly Text format).
#
# Usage:
#   python3 compile_to_wasm.py yourfile.cd
#   -> produces yourfile.wat
#
# IMPORTANT — this is a prototype, narrower than the interpreter/VM/JS
# backends (see src/wasm_compiler.py for the full explanation): only
# numbers, arithmetic, comparisons, and/or/not, if/while, and
# functions with numeric params/returns are supported. Strings and
# lists raise a clear error instead of silently miscompiling.
#
# This script produces WAT *source text*. Turning that into a runnable
# .wasm binary needs an assembler (e.g. `wat2wasm` from the WABT
# toolkit — https://github.com/WebAssembly/wabt) or a WAT-capable
# runtime (wasmtime, wasmer, Node's `WebAssembly` doesn't parse WAT
# directly). No such assembler is available in this environment, so
# this script stops at the .wat file rather than claiming success it
# can't verify.

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from lexer import Lexer
from codora_parser import Parser
from wasm_compiler import compile_to_wat, WasmNotSupported


def compile_file(codora_path):
    if not os.path.isfile(codora_path):
        print(f"Error: file not found: {codora_path}")
        sys.exit(1)

    with open(codora_path, "r", encoding="utf-8") as f:
        source = f.read()

    try:
        tokens = Lexer(source).tokenize()
        ast = Parser(tokens).parse()
        wat = compile_to_wat(ast)
    except WasmNotSupported as e:
        print(f"WASM prototype backend can't compile this program: {e}")
        print("(Only the numeric subset of Codora is supported — see src/wasm_compiler.py.)")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)

    wat_path = os.path.splitext(codora_path)[0] + ".wat"
    with open(wat_path, "w", encoding="utf-8") as f:
        f.write(wat)

    print(f"Compiled {codora_path} -> {wat_path}")
    print("This is WAT source text, not an assembled .wasm binary.")
    print("Assemble it with, e.g.: wat2wasm " + wat_path + " -o " + os.path.splitext(codora_path)[0] + ".wasm")


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 compile_to_wasm.py <file.cd>")
        sys.exit(1)
    compile_file(sys.argv[1])


if __name__ == "__main__":
    main()
