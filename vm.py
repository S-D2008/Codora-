# vm.py
# Phase 1 (bytecode VM) + Phase 2 (async/await) from ROADMAP.md.
#
# Design: every function body — sync or async — runs as a Python
# generator (`run_frame`). A sync call drives its callee's generator
# with `yield from`, so a suspend deep in a call chain (an AWAIT) just
# propagates up through every enclosing `yield from` automatically —
# no separate "can this function pause" plumbing needed.
#
# Two different *drivers* consume that same generator machinery:
#   - a blocking driver (run_program): resolves every AWAIT immediately,
#     in-order — used for plain `codora run.py --vm file.cd`.
#   - EventLoop (eventloop.py): a real single-threaded scheduler with a
#     ready queue and a virtual clock, so `spawn()`-ed tasks genuinely
#     interleave at await points instead of just running sequentially.

from bytecode import Op
from lexer import (
    TT_PLUS, TT_MINUS, TT_MUL, TT_DIV, TT_MOD,
    TT_EQEQ, TT_NEQ, TT_LT, TT_GT, TT_LTE, TT_GTE, TT_NOT,
)
from builtins_table import PURE_BUILTINS, codora_str, type_of
from sandbox import Capabilities
from eventloop import EventLoop
from ai_models import AIModelRegistry


class VMError(Exception):
    pass


class VMFunction:
    """A callable Codora value produced by MAKE_FUNCTION."""
    def __init__(self, code):
        self.code = code

    @property
    def is_async(self):
        return self.code.is_async

    def __repr__(self):
        prefix = "async " if self.is_async else ""
        return f"<{prefix}function {self.code.name}>"


class SleepTask:
    """Returned by sleep(seconds) — only meaningful once awaited."""
    def __init__(self, seconds):
        self.seconds = seconds


class Task:
    """
    A pending/running/finished call to an async function (created by
    calling an async function directly, or via spawn()). Wraps a
    generator produced by run_frame(); .step() drives it forward.
    """
    def __init__(self, vm, frame):
        self.vm = vm
        self.frame = frame
        self.gen = None
        self.done = False
        self.result = None
        self.waiters = []  # other Tasks/callbacks to resume when this completes
        self.scheduled = False

    def step(self, send_value=None):
        if self.done:
            return ("done", self.result)
        try:
            if self.gen is None:
                self.gen = run_frame(self.vm, self.frame)
                request = self.gen.send(None)
            else:
                request = self.gen.send(send_value)
            return request
        except StopIteration as stop:
            self.done = True
            self.result = stop.value
            return ("done", self.result)

    def __repr__(self):
        return f"<task {self.frame.code.name} done={self.done}>"


class Frame:
    __slots__ = ("code", "ip", "stack", "locals", "globals")

    def __init__(self, code, globals_dict, args=None):
        self.code = code
        self.ip = 0
        self.stack = []
        self.globals = globals_dict
        # The module-level frame's locals *is* the globals dict (so
        # top-level `let`s become globals); a function frame gets a
        # fresh dict, matching the tree-walker's call_env whose parent
        # is always global_env (see GRAMMAR.md: "functions are not
        # closures" — a documented current limitation of both backends).
        self.locals = globals_dict if code.name == "<module>" else {}
        if args:
            for name, value in zip(code.params, args):
                self.locals[name] = value


class VM:
    def __init__(self, capabilities=None):
        self.globals = {}
        self.capabilities = capabilities if capabilities is not None else Capabilities.allow_all()
        self._call_counts = {}   # for the JIT-lite: how often each function has been called
        self.jit = None          # wired up by jit.py if enabled
        self.event_loop = None   # wired up by eventloop.py's EventLoop when running concurrently
        self.ai_models = AIModelRegistry()

    # ---- Entry points ----
    def run_program(self, code_obj):
        """Blocking driver: runs top-level code, resolving any AWAIT immediately."""
        frame = Frame(code_obj, self.globals)
        gen = run_frame(self, frame)
        value = None
        try:
            while True:
                request = gen.send(value)
                value = self._resolve_blocking(request)
        except StopIteration as stop:
            return stop.value

    def run_program_concurrent(self, code_obj):
        """Real scheduler driver: any spawn() encountered while running
        this program runs concurrently (interleaved) via EventLoop,
        instead of only starting when awaited. Returns the top-level
        program's result."""
        from eventloop import EventLoop
        loop = EventLoop(self)
        self.event_loop = loop
        try:
            frame = Frame(code_obj, self.globals)
            top_task = Task(self, frame)
            return loop.run_until_complete(top_task)
        finally:
            self.event_loop = None

    def _resolve_blocking(self, request):
        kind = request[0]
        if kind == "sleep":
            return None  # no real event loop here — sleep is a no-op
        if kind == "await_task":
            return self._run_task_blocking(request[1])
        if kind == "kickoff":
            return None  # nothing to pre-schedule; blocking driver runs tasks on-demand anyway
        raise VMError(f"Unknown suspend request: {kind}")

    def _run_task_blocking(self, task):
        value = None
        while True:
            request = task.step(value)
            if request[0] == "done":
                return request[1]
            value = self._resolve_blocking(request)

    def run_event_loop(self, task):
        """Runs `task` (and anything it spawns/awaits) on a real
        single-threaded EventLoop, so concurrent tasks genuinely
        interleave instead of running one-at-a-time in call order."""
        return EventLoop(self).run_until_complete(task)


# ---- The core bytecode loop, as a generator so it can suspend at AWAIT ----
def run_frame(vm, frame):
    code = frame.code
    ins = code.instructions
    stack = frame.stack

    while True:
        op, arg = ins[frame.ip]
        frame.ip += 1

        if op == Op.LOAD_CONST:
            stack.append(arg)

        elif op == Op.LOAD_VAR:
            if arg in frame.locals:
                stack.append(frame.locals[arg])
            elif arg in frame.globals:
                stack.append(frame.globals[arg])
            else:
                raise VMError(f"Runtime error: undefined variable '{arg}'")

        elif op == Op.STORE_VAR:
            value = stack.pop()
            # Mirrors Environment.assign_existing() in interpreter.py:
            # reassigning a name that already exists as a global updates
            # that global (even from inside a function); otherwise it's
            # a new/updated local in the current frame.
            if arg in frame.locals:
                frame.locals[arg] = value
            elif arg in frame.globals:
                frame.globals[arg] = value
            else:
                frame.locals[arg] = value

        elif op == Op.POP:
            stack.pop()

        elif op == Op.DUP:
            stack.append(stack[-1])

        elif op == Op.UNARY_OP:
            value = stack.pop()
            if arg == TT_MINUS:
                stack.append(-value)
            elif arg == TT_NOT:
                stack.append(not is_truthy(value))
            else:
                raise VMError(f"Unknown unary operator {arg}")

        elif op == Op.BINARY_OP:
            right = stack.pop()
            left = stack.pop()
            stack.append(_binary_op(arg, left, right))

        elif op == Op.JUMP:
            frame.ip = arg

        elif op == Op.JUMP_IF_FALSE:
            value = stack.pop()
            if not is_truthy(value):
                frame.ip = arg

        elif op == Op.JUMP_IF_TRUE:
            value = stack.pop()
            if is_truthy(value):
                frame.ip = arg

        elif op == Op.BUILD_LIST:
            n = arg
            items = stack[-n:] if n else []
            del stack[len(stack) - n:]
            stack.append(list(items))

        elif op == Op.MAKE_RANGE:
            end = stack.pop()
            start = stack.pop()
            stack.append(range(start, end))

        elif op == Op.INDEX_GET:
            index = stack.pop()
            collection = stack.pop()
            try:
                stack.append(collection[index])
            except (IndexError, TypeError, KeyError):
                raise VMError(f"Runtime error: index {index} out of range")

        elif op == Op.INDEX_SET:
            value = stack.pop()
            index = stack.pop()
            collection = stack.pop()
            try:
                collection[index] = value
            except (IndexError, TypeError):
                raise VMError(f"Runtime error: cannot assign to index {index}")
            stack.append(value)

        elif op == Op.GET_ITER:
            iterable = stack.pop()
            stack.append(iter(iterable))

        elif op == Op.FOR_ITER:
            it = stack[-1]
            try:
                stack.append(next(it))
            except StopIteration:
                stack.pop()  # discard the exhausted iterator
                frame.ip = arg

        elif op == Op.MAKE_FUNCTION:
            stack.append(VMFunction(arg))

        elif op == Op.AWAIT:
            awaited = stack.pop()
            if isinstance(awaited, SleepTask):
                result = yield ("sleep", awaited.seconds)
                stack.append(result)
            elif isinstance(awaited, Task):
                if awaited.done:
                    stack.append(awaited.result)
                else:
                    result = yield ("await_task", awaited)
                    stack.append(result)
            else:
                # awaiting a plain (already-resolved) value resolves immediately
                stack.append(awaited)

        elif op == Op.CALL_BUILTIN:
            name, argcount = arg
            args = stack[-argcount:] if argcount else []
            del stack[len(stack) - argcount:]
            result = yield from _call_builtin(vm, frame, name, args)
            stack.append(result)

        elif op == Op.CALL_FUNCTION:
            argcount = arg
            func = stack.pop()
            args = stack[-argcount:] if argcount else []
            del stack[len(stack) - argcount:]
            if not isinstance(func, VMFunction):
                raise VMError(f"Runtime error: '{func}' is not a function")
            result = yield from _call_function(vm, func, args)
            stack.append(result)

        elif op == Op.RETURN:
            return stack.pop()

        else:
            raise VMError(f"Unknown opcode {op}")


def _call_function(vm, func, args):
    """Calls a VMFunction. Sync functions run to completion inline
    (via yield from, so any AWAIT inside still bubbles up correctly).
    Async functions return a Task immediately without running."""
    vm._call_counts[func.code.name] = vm._call_counts.get(func.code.name, 0) + 1

    if func.is_async:
        frame = Frame(func.code, vm.globals, args)
        return Task(vm, frame)

    # JIT-lite: once a sync function has been called enough times,
    # try to run it via the compiled-Python fast path (see jit.py).
    if vm.jit is not None:
        fast = vm.jit.maybe_compile(func.code, vm._call_counts[func.code.name])
        if fast is not None:
            return fast(vm, args)

    frame = Frame(func.code, vm.globals, args)
    result = yield from run_frame(vm, frame)
    return result


def _call_builtin(vm, frame, name, args):
    if name in PURE_BUILTINS:
        return PURE_BUILTINS[name](args)

    if name == "type_of":
        return type_of(args[0], isinstance(args[0], VMFunction))

    if name == "read_file":
        vm.capabilities.check_read(args[0])
        try:
            with open(args[0], "r", encoding="utf-8") as f:
                return f.read()
        except OSError as e:
            raise VMError(f"Runtime error: could not read file '{args[0]}': {e}")

    if name == "write_file":
        vm.capabilities.check_write(args[0])
        try:
            with open(args[0], "w", encoding="utf-8") as f:
                f.write(str(args[1]))
            return None
        except OSError as e:
            raise VMError(f"Runtime error: could not write file '{args[0]}': {e}")

    if name == "append_file":
        vm.capabilities.check_write(args[0])
        try:
            with open(args[0], "a", encoding="utf-8") as f:
                f.write(str(args[1]))
            return None
        except OSError as e:
            raise VMError(f"Runtime error: could not append to file '{args[0]}': {e}")

    if name == "sleep":
        return SleepTask(args[0])

    if name == "spawn":
        func_name = args[0]
        call_args = args[1:]
        func = frame.globals.get(func_name) or frame.locals.get(func_name)
        if not isinstance(func, VMFunction):
            raise VMError(f"Runtime error: spawn() target '{func_name}' is not a function")
        new_frame = Frame(func.code, vm.globals, call_args)
        task = Task(vm, new_frame)
        if vm.event_loop is not None:
            # Under the real scheduler, spawn() starts the task running
            # concurrently right away rather than waiting for an await.
            vm.event_loop.spawn_now(task)
        return task

    if name == "gather":
        # First, make sure every Task argument is actually running
        # (spawn() only constructs a Task; scheduling happens lazily on
        # first await — see EventLoop.run_until_complete). Kicking all
        # of them off *before* awaiting any one of them individually is
        # what makes gather() genuinely concurrent instead of
        # accidentally serializing them.
        for a in args:
            if isinstance(a, Task) and not a.done and not a.scheduled:
                yield ("kickoff", a)

        results = []
        for a in args:
            if isinstance(a, SleepTask):
                results.append((yield ("sleep", a.seconds)))
            elif isinstance(a, Task):
                if a.done:
                    results.append(a.result)
                else:
                    results.append((yield ("await_task", a)))
            else:
                results.append(a)
        return results

    # ---- Built-in AI stdlib (src/ai_models.py) ----
    # Real, local, from-scratch models — no network, no API key.
    if name == "ai_train_classifier":
        vm.ai_models.train_classifier(args[0], args[1], args[2])
        return None

    if name == "ai_classify":
        return vm.ai_models.classify(args[0], args[1])

    if name == "ai_train_text":
        vm.ai_models.train_text(args[0], args[1])
        return None

    if name == "ai_generate_text":
        return vm.ai_models.generate_text(args[0], args[1], args[2])

    raise VMError(f"Runtime error: unknown built-in '{name}'")
    yield  # pragma: no cover — makes this a generator function unconditionally


def is_truthy(value):
    if value is None or value is False or value == 0:
        return False
    return True


def _binary_op(op, left, right):
    if op == TT_PLUS:
        return left + right
    if op == TT_MINUS:
        return left - right
    if op == TT_MUL:
        return left * right
    if op == TT_DIV:
        return left / right
    if op == TT_MOD:
        return left % right
    if op == TT_EQEQ:
        return left == right
    if op == TT_NEQ:
        return left != right
    if op == TT_LT:
        return left < right
    if op == TT_GT:
        return left > right
    if op == TT_LTE:
        return left <= right
    if op == TT_GTE:
        return left >= right
    raise VMError(f"Unknown binary operator {op}")
