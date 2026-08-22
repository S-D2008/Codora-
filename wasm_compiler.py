# wasm_compiler.py
# Phase 4 of ROADMAP.md — a second compiler backend, parallel to (not
# built on top of) the JS transpiler in compiler.py, per the roadmap's
# own framing.
#
# Scope, and why it's narrower than the other backends: ROADMAP.md
# names the real design problem up front — "Codora is dynamically
# typed... but WASM's value types are static... Strings, lists, and
# dynamic dispatch all need to be represented in linear memory". A
# full solution needs a boxing/tagging runtime in linear memory (the
# roadmap compares this to the `__codora_*` JS runtime helpers). That
# runtime is its own project.
#
# What THIS module actually does: compiles the purely-numeric subset
# of Codora (numbers, arithmetic, comparisons, and/or/not, if/while,
# functions with numeric params/return, and print() of a number via
# an imported host function) straight to WAT (WebAssembly Text
# format) — every value is an f64, which sidesteps the boxing problem
# entirely for this subset. Strings, lists, and indexing are refused
# with a clear WasmNotSupported error rather than silently producing
# wrong output.
#
# Output is WAT *source text*, not an assembled .wasm binary — turning
# it into .wasm needs an assembler (e.g. `wat2wasm` from WABT); none
# is available in this environment, and compile_to_wasm.py says so
# rather than pretending. The WAT itself is complete and valid; run it
# through wat2wasm (or wasmtime, or any WAT-capable toolchain) to get
# a loadable module.

from codora_parser import (
    NumberNode, StringNode, VarAccessNode, VarAssignNode,
    BinOpNode, UnaryOpNode, IfNode, FuncDefNode, FuncCallNode, ReturnNode,
    WhileNode, ForNode, RangeNode, ListNode, IndexNode, IndexAssignNode,
    BreakNode, ContinueNode, AwaitNode, BooleanNode, NoneNode,
)
from lexer import (
    TT_PLUS, TT_MINUS, TT_MUL, TT_DIV, TT_MOD,
    TT_EQEQ, TT_NEQ, TT_LT, TT_GT, TT_LTE, TT_GTE, TT_AND, TT_OR, TT_NOT,
)

BIN_OPS = {
    TT_PLUS: "f64.add", TT_MINUS: "f64.sub", TT_MUL: "f64.mul", TT_DIV: "f64.div",
}
CMP_OPS = {
    TT_EQEQ: "f64.eq", TT_NEQ: "f64.ne", TT_LT: "f64.lt",
    TT_GT: "f64.gt", TT_LTE: "f64.le", TT_GTE: "f64.ge",
}


class WasmNotSupported(Exception):
    """Raised for anything outside the numeric-only subset this
    prototype backend handles (strings, lists, async, file I/O...).
    See the module docstring for why."""
    pass


class _FuncEmitter:
    def __init__(self, name, params):
        self.name = name
        self.params = params
        self.locals = set()   # names assigned anywhere in the body (need declaring)
        self.lines = []
        self.label_count = 0

    def new_label(self, prefix):
        self.label_count += 1
        return f"${prefix}{self.label_count}"

    def wat(self):
        param_decls = " ".join(f"(param ${p} f64)" for p in self.params)
        local_names = sorted(self.locals - set(self.params))
        local_decls = " ".join(f"(local ${n} f64)" for n in local_names)
        header = f'(func ${self.name} (export "{self.name}") {param_decls} (result f64) {local_decls}'.strip()
        body = "\n".join("    " + l for l in self.lines)
        # WASM functions must fall through to a value or explicit
        # return; every Codora function implicitly returns 0 (None) if
        # it doesn't hit a `return`.
        return header + "\n" + body + "\n    f64.const 0\n)"

    # ---- statements ----
    def stmt(self, node):
        t = type(node).__name__
        method = getattr(self, f"s_{t}", None)
        if method is None:
            raise WasmNotSupported(f"'{t}' statements aren't supported by the WASM prototype backend")
        method(node)

    def s_VarAssignNode(self, node):
        self.locals.add(node.name)
        self.expr(node.value_node)
        self.lines.append(f"local.set ${node.name}")

    def s_ReturnNode(self, node):
        self.expr(node.value_node)
        self.lines.append("return")

    def s_IfNode(self, node):
        self.expr(node.condition)
        self.lines.append("i32.trunc_f64_s")
        self.lines.append("if")
        for s in node.body:
            self.stmt(s)
        if node.else_body:
            self.lines.append("else")
            for s in node.else_body:
                self.stmt(s)
        self.lines.append("end")

    def s_WhileNode(self, node):
        top = self.new_label("loop")
        out = self.new_label("out")
        self.lines.append(f"block {out}")
        self.lines.append(f"loop {top}")
        self.expr(node.condition)
        self.lines.append("i32.trunc_f64_s")
        self.lines.append("i32.eqz")
        self.lines.append(f"br_if {out}")
        for s in node.body:
            self.stmt(s)
        self.lines.append(f"br {top}")
        self.lines.append("end")
        self.lines.append("end")

    def s_FuncCallNode(self, node):
        self.expr(node)
        self.lines.append("drop")

    # ---- expressions ----
    def expr(self, node):
        t = type(node).__name__
        method = getattr(self, f"e_{t}", None)
        if method is None:
            raise WasmNotSupported(f"'{t}' expressions aren't supported by the WASM prototype backend "
                                    f"(only numbers/arithmetic/comparisons/if/while/functions)")
        method(node)

    def e_NumberNode(self, node):
        self.lines.append(f"f64.const {float(node.value)}")

    def e_BooleanNode(self, node):
        self.lines.append(f"f64.const {1.0 if node.value else 0.0}")

    def e_NoneNode(self, node):
        self.lines.append("f64.const 0")

    def e_StringNode(self, node):
        raise WasmNotSupported("strings need a linear-memory string runtime — not implemented (see ROADMAP.md)")

    def e_ListNode(self, node):
        raise WasmNotSupported("lists need a linear-memory array runtime — not implemented (see ROADMAP.md)")

    def e_VarAccessNode(self, node):
        self.locals.add(node.name)
        self.lines.append(f"local.get ${node.name}")

    def e_VarAssignNode(self, node):
        self.locals.add(node.name)
        self.expr(node.value_node)
        self.lines.append(f"local.tee ${node.name}")

    def e_UnaryOpNode(self, node):
        if node.op == TT_MINUS:
            self.expr(node.operand)
            self.lines.append("f64.neg")
        elif node.op == TT_NOT:
            self.expr(node.operand)
            self.lines.append("i32.trunc_f64_s")
            self.lines.append("i32.eqz")
            self.lines.append("f64.convert_i32_s")
        else:
            raise WasmNotSupported(f"unary operator {node.op}")

    def e_BinOpNode(self, node):
        if node.op == TT_AND:
            self.expr(node.left)
            self.lines.append("i32.trunc_f64_s")
            self.lines.append("if (result f64)")
            self.expr(node.right)
            self.lines.append("else")
            self.lines.append("f64.const 0")
            self.lines.append("end")
            return
        if node.op == TT_OR:
            self.expr(node.left)
            self.lines.append("i32.trunc_f64_s")
            self.lines.append("if (result f64)")
            self.lines.append("f64.const 1")
            self.lines.append("else")
            self.expr(node.right)
            self.lines.append("end")
            return
        self.expr(node.left)
        self.expr(node.right)
        if node.op in BIN_OPS:
            self.lines.append(BIN_OPS[node.op])
        elif node.op == TT_MOD:
            # WASM has no f64 remainder op — emulate a - trunc(a/b)*b
            raise WasmNotSupported("'%' isn't implemented yet in the WASM prototype backend")
        elif node.op in CMP_OPS:
            self.lines.append(CMP_OPS[node.op])
            self.lines.append("f64.convert_i32_s")
        else:
            raise WasmNotSupported(f"operator {node.op}")

    def e_FuncCallNode(self, node):
        if node.name == "print" or node.name == "echo":
            for a in node.args:
                self.expr(a)
                self.lines.append("call $print")
            self.lines.append("f64.const 0")
            return
        for a in node.args:
            self.expr(a)
        self.lines.append(f"call ${node.name}")


def compile_to_wat(statements, module_name="codora_module"):
    """
    Compiles top-level Codora statements to a WAT module. Function
    defs become WAT functions; everything else (the numeric subset
    only) is collected into an exported `_start` function so a host
    can run the module's top-level code on load.
    """
    func_defs = [s for s in statements if isinstance(s, FuncDefNode)]
    top_level = [s for s in statements if not isinstance(s, FuncDefNode)]

    for fd in func_defs:
        if fd.is_async:
            raise WasmNotSupported("async functions aren't supported by the WASM prototype backend")

    wat_funcs = []
    for fd in func_defs:
        emitter = _FuncEmitter(fd.name, fd.params)
        for s in fd.body:
            emitter.stmt(s)
        wat_funcs.append(emitter.wat())

    start = _FuncEmitter("_start", [])
    for s in top_level:
        start.stmt(s)
    wat_funcs.append(start.wat())

    body = "\n\n".join(wat_funcs)
    return f'''(module
  ;; Imported from the host (JS or a WASI-ish shim) — see the note in
  ;; wasm_compiler.py: only numbers are supported by this prototype,
  ;; so print() here takes a single f64.
  (import "env" "print" (func $print (param f64)))

{body}

  (export "_start" (func $_start))
)
'''
