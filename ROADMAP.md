# Codora Roadmap

This tracks the gap between where Codora is today and the longer-term
goals: a bytecode VM, concurrency, a JIT, WebAssembly output, and a
security/sandboxing story. Phases 1–4 below were originally listed in
build order because each depends on the one before it. That
dependency order held: the VM (Phase 1) was built first, and
concurrency (Phase 2) is built directly on top of it.

## Where things stand today

Done:
- Hand-written lexer → parser → AST (see [`GRAMMAR.md`](GRAMMAR.md)),
  now including `and`/`or`/`not`, `elif`, `break`/`continue`, unary
  minus, boolean/`none` literals, and `async func`/`await`
- Tree-walking interpreter (`src/interpreter.py`)
- **A bytecode VM** (`src/bytecode.py`, `src/vmcompile.py`, `src/vm.py`)
  — run any program with `python3 run.py --vm file.cd`, or see its
  disassembly with `--dis`. Verified to produce byte-identical output
  to the tree-walker across every example in `examples/`
  (`tests/test_vm.py`).
- **Real async/await concurrency** (`src/eventloop.py`) — `async
  func`, `await`, `spawn()`, `gather()`, `sleep()`. `spawn()`-ed tasks
  genuinely interleave (see `examples/async_demo.cd`: three tasks
  sleeping 3s/1s/2s resume in 1s/2s/3s order, not call order) via a
  single-threaded event loop with a virtual clock, not just sequential
  blocking. Works identically on the interpreter (synchronous
  fallback — see below), the VM (real coroutine suspension), and the
  JS backend (native `async`/`await`).
- **A JIT-lite** (`src/jit.py`) — `python3 run.py --vm --jit file.cd`.
  Once a function has been called `HOT_THRESHOLD` times, its AST is
  re-emitted as real Python source, `compile()`+`exec()`'d once, and
  called directly from then on — skipping the VM's opcode loop
  entirely. ~17x measured speedup on a numeric hot-loop benchmark.
  Falls back silently and correctly to the ordinary VM path for
  anything outside its subset (strings, recursion, lists, async).
- **A capability-based sandbox** (`src/sandbox.py`) — `read_file` /
  `write_file` / `append_file` now check a `Capabilities` object
  instead of having ambient access to the whole filesystem. Defaults
  to `allow_all()` (today's old behavior) unless a host explicitly
  passes a restricted one to `Interpreter(capabilities=...)` or
  `VM(capabilities=...)`. See `tests/test_sandbox.py`.
- **A WASM prototype backend** (`src/wasm_compiler.py`,
  `compile_to_wasm.py`) — compiles the numeric subset of Codora
  (numbers, arithmetic, comparisons, `and`/`or`/`not`, `if`/`while`,
  functions with numeric params/returns) to WAT (WebAssembly Text).
  See "Phase 4" below for exactly what this does and doesn't cover.
- AST-to-JavaScript transpiler (`src/compiler.py`), so Codora runs in
  any browser with no install
- Standard library: string, math, list, and type-conversion
  built-ins (identical behavior across all backends — see
  `examples/stdlib.cd`)
- Desktop distribution via PyInstaller (Windows/Linux/macOS
  executables), CI for tests + builds

Not started / explicitly out of scope so far: a *native-code* JIT
(the JIT-lite compiles to Python source, not machine code), a
WASM string/list runtime (linear-memory boxing), true block-level
scoping in the VM, closures, actor-based concurrency, mobile targets.

## Phase 1 — Bytecode VM ✅ done

Delivered as scoped: a compact stack-based instruction set
(`src/bytecode.py`), an AST→bytecode compiler (`src/vmcompile.py`),
and a VM loop with an explicit frame stack (`src/vm.py`). Every
existing example/test passes identically under `--vm` as under the
tree-walker (`tests/test_vm.py`).

One deliberate simplification vs. the tree-walker: the VM does not
give each block (`if`/`while`/`for` body) its own scope — all of a
function's locals live in one flat dict per call frame. This means a
variable shadowed inside a block in the interpreter is instead
*reused* across the whole function in the VM. Invisible for typical
programs, but a real, documented difference (see `GRAMMAR.md`).

## Phase 2 — Concurrency (async/await) ✅ done

Built as coroutines on top of the VM, exactly as scoped: each
function body — sync or async — runs as a Python generator
(`run_frame` in `vm.py`); a sync call drives its callee's generator
with `yield from`, so an `AWAIT` deep in a call chain propagates its
suspend request up through every enclosing frame automatically.

Two different **drivers** consume that same generator machinery:
- **Blocking driver** (`VM.run_program`) — resolves every `await`
  immediately, in program order. This is what plain `python3 run.py
  --vm file.cd` uses when the file's top-level code isn't itself
  async. No real interleaving, but correct, deterministic results.
- **`EventLoop`** (`src/eventloop.py`) — a real single-threaded
  scheduler: a ready queue plus a *virtual* clock (so `sleep()` calls
  don't actually block wall-clock time — the clock jumps forward to
  the next pending timer once nothing else is runnable). This is what
  makes `spawn()`-ed tasks genuinely concurrent. `run.py` switches to
  this automatically when the file's last top-level statement is a
  bare call to an `async func` (the common `main()` pattern).

Built-ins: `spawn(func_name, args...)` (starts a task), `await`,
`sleep(seconds)` (a virtual, not real, timer), `gather(t1, t2, ...)`
(await several tasks concurrently, return their results as a list).

Async built-ins beyond timers (non-blocking file I/O, HTTP) are not
implemented — `read_file`/`write_file`/`append_file` are still
synchronous, capability-checked calls (see the sandbox section).

**Backend parity note:** the tree-walking interpreter can't do real
coroutine suspension (it's just recursive Python calls with no
explicit stack Codora controls — this was the original reason Phase 1
existed at all). So in the interpreter, `async func` bodies run
synchronously to completion and `await` just unwraps the result
immediately (`exec_AwaitNode` in `interpreter.py`, `Task` class).
Programs get the same *values* back either way, but only `--vm` (or
the JS backend, which has native `async`/`await`) gives you actual
concurrent interleaving.

## Phase 3 — JIT ✅ done, narrower version as scoped

Delivered exactly the narrow version this roadmap called for — "not
a general-purpose JIT... profile which functions run most, and only
JIT those... target a simple, well-supported backend rather than
hand-rolling native codegen." `src/jit.py`'s backend is Python itself:
a hot function's AST is re-emitted as real Python source text,
`compile()`+`exec()`'d once, and the resulting native Python callable
is invoked directly from then on — skipping the VM's opcode dispatch
loop entirely for that function.

Coverage is deliberately partial: only straight-line arithmetic,
comparisons, `if`/`else`, and `while` loops over numbers — no lists,
strings, function calls, or async. Anything else makes
`maybe_compile()` return `None` and the VM silently falls back to
the ordinary bytecode path — this is purely a speed optimization,
never a semantics change (verified: `tests/test_vm.py` output is
identical with `--jit` on or off).

A genuine *native-code* JIT (machine code, not Python) remains
unstarted and is a substantially larger project — worth revisiting
only if the Python-source JIT-lite turns out not to be fast enough
for a real use case.

## Phase 4 — WebAssembly target — prototype done, scoped narrower than "full"

`src/wasm_compiler.py` compiles the **numeric subset only** of Codora
— numbers, arithmetic, comparisons, `and`/`or`/`not`, `if`/`while`,
and functions with numeric params/returns — straight to WAT
(WebAssembly Text), using `f64` for every value. That sidesteps this
phase's originally-identified core problem (Codora is dynamically
typed; WASM's value types are static) for this subset, by simply not
supporting the parts that need dynamic typing yet.

**Explicitly not done, and refused with a clear error rather than
silently miscompiled:**
- Strings and lists — these need a linear-memory runtime that
  boxes/tags values (similar in spirit to the `__codora_*` JS runtime
  helpers in `compiler.py`, but a materially bigger undertaking since
  WASM has no native string/array/object types at all). Not started.
- `async`/`await`, file I/O, and any other built-in beyond `print` of
  a number
- `%` (modulo) — WASM has no `f64` remainder instruction; needs a
  small emulation (`a - trunc(a/b)*b`) that isn't implemented yet

**Also not done: assembling to an actual `.wasm` binary.**
`compile_to_wasm.py` produces WAT *source text* — turning that into a
loadable `.wasm` module needs an assembler (`wat2wasm` from the WABT
toolkit, or a WAT-capable runtime like wasmtime/wasmer). No such tool
is available in the environment this was built in, so the generated
`.wat` has been checked for structural validity (balanced
parens/blocks) but not run through a real WASM validator or engine.
Treat it as unverified until someone runs `wat2wasm` on it.

No mobile target exists at all (no build pipeline for iOS/Android);
not scoped here.

## Security / sandboxing — ongoing property, meaningfully improved

- **Sandboxing: done for file I/O.** `src/sandbox.py`'s
  `Capabilities` class replaces the old ambient-authority model
  (any script could `read_file`/`write_file`/`append_file` any path
  the host process could reach) with an explicit allow-list, checked
  on every file built-in in both the interpreter and the VM
  (`tests/test_sandbox.py`). Defaults to `allow_all()` so existing
  scripts/examples keep working unchanged; a host embedding Codora
  opts into restriction explicitly.
- **Memory safety**: still inherited "for free" from running inside
  Python/JS — unchanged by this round of work. This stops being
  automatic once a *native* JIT or a WASM string/list runtime with
  raw linear-memory pointer arithmetic is added — those will need
  explicit bounds checking. The current JIT-lite compiles to Python
  source (not raw memory access), so it doesn't introduce new memory
  safety risk; a future native-code JIT would.
- **Network / process / environment capabilities**: not modeled at
  all yet — there are no network or subprocess built-ins in Codora
  today, so there's nothing to restrict there yet, but if any get
  added they should go through `Capabilities` too, not ambient access.
- **FRP-style safety**: still a stretch goal / different paradigm
  from Codora's imperative model — not attempted, no change from
  before.

## Suggested next steps

With Phases 1–4 all delivered in some form, the highest-value next
efforts are, roughly in order of leverage:
1. Closures + true block scoping in the VM — the biggest *semantic*
   gap left between the interpreter and the VM, and the thing most
   likely to surprise someone porting real code.
2. A real WASM linear-memory runtime for strings/lists — the WASM
   backend is a genuine prototype today, not something to ship.
3. Revisit whether the JIT-lite is "enough", or whether a real
   native-code JIT is worth the substantially larger investment —
   only decide this once there's a concrete workload that needs it.
