# jit.py
# Phase 3 of ROADMAP.md — deliberately the narrow version it scopes:
# "not a general-purpose JIT like V8's... profile which functions run
# most, and only JIT those... target a simple, well-supported backend
# rather than hand-rolling native codegen."
#
# This backend is Python itself: a hot Codora function gets translated
# to a real Python function (source text -> compile() -> exec()),
# which CPython then runs as normal Python bytecode — every dispatch,
# every arithmetic op, every branch skips the VM's opcode-interpreting
# loop entirely. That's a legitimate "compile to a faster backend at
# runtime", just not a native-code one; a true machine-code JIT is a
# separate, much larger effort the roadmap explicitly says is worth
# reconsidering after this is in place.
#
# Coverage is deliberately partial: only function bodies built entirely
# out of straight-line arithmetic, comparisons, if/else, and while
# loops — no lists, no calls to other functions, no async — compile.
# Anything else falls back to the ordinary bytecode VM path, silently
# and correctly (this is a speed optimization, never a semantics
# change), by returning None from maybe_compile().

from codora_parser import (
    NumberNode, StringNode, VarAccessNode, VarAssignNode,
    BinOpNode, UnaryOpNode, IfNode, ReturnNode, WhileNode,
    BooleanNode, NoneNode,
)
from lexer import (
    TT_PLUS, TT_MINUS, TT_MUL, TT_DIV, TT_MOD,
    TT_EQEQ, TT_NEQ, TT_LT, TT_GT, TT_LTE, TT_GTE, TT_AND, TT_OR, TT_NOT,
)

PY_OPS = {
    TT_PLUS: "+", TT_MINUS: "-", TT_MUL: "*", TT_DIV: "/", TT_MOD: "%",
    TT_EQEQ: "==", TT_NEQ: "!=", TT_LT: "<", TT_GT: ">", TT_LTE: "<=", TT_GTE: ">=",
    TT_AND: "and", TT_OR: "or",
}

HOT_THRESHOLD = 50   # call count before a function is considered "hot"


class NotJittable(Exception):
    pass


class _PyEmitter:
    """Translates a restricted subset of Codora AST directly into
    Python source text. Raises NotJittable for anything outside that
    subset (list/string ops, calls, for-loops, async, etc.) so the
    caller can fall back to the bytecode VM with zero behavior change."""

    def __init__(self, params):
        self.params = params
        self.lines = []
        self.indent = 1

    def emit(self, line):
        self.lines.append(("    " * self.indent) + line)

    def block(self, stmts):
        if not stmts:
            self.emit("pass")
            return
        for s in stmts:
            self.stmt(s)

    def stmt(self, node):
        t = type(node).__name__
        if t == "VarAssignNode":
            self.emit(f"{self._name(node.name)} = {self.expr(node.value_node)}")
        elif t == "ReturnNode":
            self.emit(f"return {self.expr(node.value_node)}")
        elif t == "IfNode":
            self.emit(f"if {self.expr(node.condition)}:")
            self.indent += 1
            self.block(node.body)
            self.indent -= 1
            if node.else_body is not None:
                self.emit("else:")
                self.indent += 1
                self.block(node.else_body)
                self.indent -= 1
        elif t == "WhileNode":
            self.emit(f"while {self.expr(node.condition)}:")
            self.indent += 1
            self.block(node.body)
            self.indent -= 1
        else:
            raise NotJittable(f"statement type {t} not supported by the JIT-lite")

    def expr(self, node):
        t = type(node).__name__
        if t == "NumberNode":
            return repr(node.value)
        if t == "BooleanNode":
            return "True" if node.value else "False"
        if t == "NoneNode":
            return "None"
        if t == "StringNode":
            raise NotJittable("string values not supported by the JIT-lite")
        if t == "VarAccessNode":
            return self._name(node.name)
        if t == "UnaryOpNode":
            if node.op == TT_MINUS:
                return f"(-{self.expr(node.operand)})"
            if node.op == TT_NOT:
                return f"(not {self.expr(node.operand)})"
            raise NotJittable(f"unary operator {node.op}")
        if t == "BinOpNode":
            op = PY_OPS.get(node.op)
            if op is None:
                raise NotJittable(f"operator {node.op} not supported by the JIT-lite")
            return f"({self.expr(node.left)} {op} {self.expr(node.right)})"
        raise NotJittable(f"expression type {t} not supported by the JIT-lite (no calls/lists/recursion)")

    def _name(self, name):
        return f"p_{name}"


class Jit:
    def __init__(self, threshold=HOT_THRESHOLD):
        self.threshold = threshold
        self._compiled = {}      # code.name -> compiled Python callable, or False if unjittable
        self._source = {}        # code.name -> generated source, for --dis/debugging

    def maybe_compile(self, code, call_count):
        if code.name in self._compiled:
            fn = self._compiled[code.name]
            return fn if fn is not False else None

        if call_count < self.threshold:
            return None

        try:
            fn, source = self._compile(code)
        except NotJittable:
            self._compiled[code.name] = False
            return None

        self._compiled[code.name] = fn
        self._source[code.name] = source
        return fn

    def _compile(self, code):
        emitter = _PyEmitter(code.params)
        # Need the original AST to emit Python from — vmcompile doesn't
        # currently retain it on CodeObject, so this JIT only fires for
        # functions compiled with `attach_ast=True` (see vmcompile.py).
        if not getattr(code, "ast_body", None):
            raise NotJittable("no AST attached to this CodeObject")

        params_sig = ", ".join(f"p_{p}" for p in code.params)
        emitter.block(code.ast_body)
        src = f"def _jit_{code.name}({params_sig}):\n" + "\n".join(emitter.lines) + "\n"

        namespace = {}
        exec(compile(src, f"<codora-jit:{code.name}>", "exec"), namespace)
        py_func = namespace[f"_jit_{code.name}"]

        def call_from_vm(vm, args):
            return py_func(*args)

        return call_from_vm, src

    def disassemble(self, name):
        return self._source.get(name, "<not jitted>")
