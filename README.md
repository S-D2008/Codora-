# Codora

Codora is a simple, beginner-friendly programming language with a clean,
easy-to-read syntax. It's built as a tree-walking interpreter so it's easy
to understand, extend, and run anywhere Python runs (Windows, Linux, macOS).

```codora
let x = 5
let y = 10
print(x + y)

if x < y {
    print("x is smaller")
}

func add(a, b) {
    return a + b
}

print("3 + 4 =", add(3, 4))
```

## Requirements

Codora currently runs on top of Python 3.8+ (this is the engine, not
something Codora programmers need to know or write). Install Python from
[python.org](https://www.python.org/downloads/) if you don't have it.

**Prefer not to install Python?** Standalone executables (no Python
required) are built automatically for Windows, Linux, and macOS — see
[Standalone executables](#standalone-executables) below.

## Installation

Clone this repository:

```bash
git clone https://github.com/YOUR_USERNAME/codora.git
cd codora
```

No other dependencies are required — Codora uses only the Python standard
library.

## Usage

Run any `.cd` file with:

```bash
python3 run.py examples/hello.cd
```

On Windows, use `python` instead of `python3`:

```bash
python run.py examples/hello.cd
```

### Bytecode VM, JIT, and disassembly

Codora also ships a bytecode VM as an alternative to the default
tree-walking interpreter — same language, same output, different
execution engine:

```bash
python3 run.py --vm examples/hello.cd        # run via the bytecode VM
python3 run.py --vm --jit examples/hello.cd  # + JIT-lite for hot functions
python3 run.py --dis examples/hello.cd       # print the bytecode instead of running it
```

See [`ROADMAP.md`](ROADMAP.md) for how the VM, JIT, and async/await
concurrency actually work under the hood.

### Concurrency (async/await)

```codora
async func slow_task(label, seconds) {
    await sleep(seconds)
    print(label, "done")
    return seconds
}

async func main() {
    let a = spawn(slow_task, "A", 3)
    let b = spawn(slow_task, "B", 1)
    let results = gather(a, b)
    print("all done:", results)
}

main()
```

Run this with `python3 run.py --vm examples/async_demo.cd` to see
real concurrent scheduling — task B (1s) finishes before task A (3s),
even though A was spawned first. See
[`examples/async_demo.cd`](examples/async_demo.cd).

### Sandboxing untrusted code

By default, Codora scripts have the same file access as the process
running them (matches earlier versions of Codora). To run untrusted
code safely, pass a restricted `Capabilities` object:

```python
from interpreter import Interpreter
from sandbox import Capabilities

caps = Capabilities.restricted(read_paths=["/safe/dir"], write_paths=["/safe/dir"])
Interpreter(capabilities=caps).run(ast)
```

The same `capabilities=` argument works on `VM(...)`. See
[`src/sandbox.py`](src/sandbox.py) and
[`tests/test_sandbox.py`](tests/test_sandbox.py).

## Running Codora in a browser

Codora code can also run natively in any web browser — no Python, no
installation. This works by compiling Codora to real JavaScript (via
[`src/compiler.py`](src/compiler.py)), which every browser already
knows how to run.

```bash
python3 compile_to_html.py examples/hello.cd
```

This produces `examples/hello.html`. Open that file directly in any
browser (Chrome, Firefox, Safari, Edge) — even by double-tapping it on
your phone — and the Codora program runs right there on the page.

Note: `read_file` / `write_file` / `append_file` are interpreter-only
(a browser page can't freely read/write your filesystem for security
reasons) — everything else compiles to the browser the same way it
runs in the interpreter.

## Running Codora as WebAssembly (prototype)

Codora also has a *prototype* WASM backend for the numeric subset of
the language (numbers, arithmetic, comparisons, `and`/`or`/`not`,
`if`/`while`, functions with numeric params/returns — no strings or
lists yet):

```bash
python3 compile_to_wasm.py examples/wasm_numeric.cd
```

This produces a `.wat` (WebAssembly Text) file. Turning that into a
runnable `.wasm` binary needs an assembler such as
[`wat2wasm`](https://github.com/WebAssembly/wabt) — see
[`ROADMAP.md`](ROADMAP.md) for exactly what this backend does and
doesn't cover yet.

## Standalone executables

For users who don't want to install Python, every
[GitHub Release](../../releases) includes prebuilt executables:

- `codora-windows.exe` — Windows
- `codora-linux` — Linux
- `codora-macos` — macOS

Download the one for your OS, then run it directly:

```bash
./codora-linux examples/hello.cd
```

```powershell
codora-windows.exe examples\hello.cd
```

These are built automatically by GitHub Actions
([`build.yml`](.github/workflows/build.yml)) whenever a new release is
published, using [PyInstaller](https://pyinstaller.org/).

## Language features

- Variables: `let x = 5`
- Math: `+ - * / %`, unary minus `-x`
- Strings: `"hello"`
- Booleans: `true`, `false`, `none`
- Comparisons: `== != < > <= >=`
- Boolean logic: `and`, `or`, `not` (short-circuiting)
- Conditionals: `if { } elif { } else { }`
- Loops: `while { }`, `for x in 0..5 { }`, `for item in list { }`,
  `break`, `continue`
- Functions: `func name(params) { return value }`
- Concurrency: `async func`, `await`, `spawn(func, args...)`,
  `gather(task1, task2, ...)`, `sleep(seconds)` — see
  [`examples/async_demo.cd`](examples/async_demo.cd)
- Lists: `[1, 2, 3]`, indexing `list[0]`, assignment `list[0] = x`
- Built-ins:
  - `print(...)` / `echo(...)` (synonyms), `len(list)`
  - Lists: `push(list, item)`, `pop(list)`, `sort(list)`, `reverse(list_or_string)`, `contains(collection, item)`
  - Strings: `upper(s)`, `lower(s)`, `trim(s)`, `split(s, sep)`, `join(list, sep)`, `replace(s, old, new)`
  - Types: `to_string(x)`, `to_number(x)`, `type_of(x)`
  - Math: `abs(x)`, `min(...)`, `max(...)`, `round(x)`, `floor(x)`, `ceil(x)`, `sqrt(x)`, `pow(x, y)`
  - Files (interpreter/VM, capability-checked — see
    [Sandboxing](#sandboxing-untrusted-code)): `read_file(path)`, `write_file(path, text)`, `append_file(path, text)`
- Comments: `// like this`

Every built-in above works identically whether you run Codora through
the interpreter, the bytecode VM, or compile it to JavaScript (see
[`examples/stdlib.cd`](examples/stdlib.cd)) — file I/O is the
one exception, since a browser page can't touch your filesystem.

See the [`examples/`](examples) folder for full sample programs,
[`GRAMMAR.md`](GRAMMAR.md) for the formal EBNF grammar, and
[`ROADMAP.md`](ROADMAP.md) for what's implemented vs. still a
prototype (VM, JIT, WASM, concurrency, sandboxing).

## Project structure

```
codora/
├── run.py                 # entry point: python3 run.py [--vm] [--jit] [--dis] file.cd
├── compile_to_html.py     # compiles a .cd file to a runnable webpage
├── compile_to_wasm.py     # compiles the numeric subset to WAT (prototype)
├── codora.spec             # PyInstaller config for standalone executables
├── src/
│   ├── lexer.py            # text -> tokens
│   ├── codora_parser.py     # tokens -> AST
│   ├── interpreter.py      # AST -> execution (tree-walker)
│   ├── compiler.py         # AST -> JavaScript (runs .cd in a browser)
│   ├── bytecode.py         # VM opcode/CodeObject definitions
│   ├── vmcompile.py        # AST -> bytecode compiler
│   ├── vm.py               # the bytecode VM + async/await coroutine machinery
│   ├── eventloop.py        # single-threaded event loop for real concurrency
│   ├── jit.py               # hot-function JIT-lite (AST -> Python source)
│   ├── builtins_table.py   # pure stdlib built-ins shared by the VM
│   ├── sandbox.py          # capability-based file-access sandbox
│   └── wasm_compiler.py    # AST (numeric subset) -> WAT (prototype)
├── examples/               # sample .cd programs
├── tests/                  # smoke tests (interpreter, VM, JS compiler, sandbox)
└── .github/workflows/
    ├── test.yml             # runs tests on every push (Windows/Linux/macOS)
    └── build.yml            # builds standalone executables on release
```

## Contributing

Issues and pull requests are welcome. This is an early-stage language —
loops, lists, and core control flow work today; more features (for-loops,
richer standard library, better error messages) are actively being added.

## License

Apache License 2.0 — see [LICENSE](LICENSE).
