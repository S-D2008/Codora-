# compiler.py
# The Codora-to-JavaScript Compiler
#
# Job: take the same AST the interpreter walks, and instead of
# executing it directly, emit real JavaScript source code. That JS
# can then run natively in any browser — no Python required at all.
#
# This reuses the existing lexer + parser untouched. Only a new
# "backend" is added: instead of an Interpreter that executes the
# tree, a Compiler that translates the tree into another language.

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

# Map Codora operator tokens to their JavaScript equivalents.
JS_OPS = {
    TT_PLUS: "+",
    TT_MINUS: "-",
    TT_MUL: "*",
    TT_DIV: "/",
    TT_MOD: "%",
    TT_EQEQ: "===",
    TT_NEQ: "!==",
    TT_LT: "<",
    TT_GT: ">",
    TT_LTE: "<=",
    TT_GTE: ">=",
    TT_AND: "&&",
    TT_OR: "||",
}

# Built-in Codora functions that map directly to a JS runtime helper.
# (Defined in the JS_RUNTIME preamble below.)
BUILTIN_MAP = {
    "print": "__codora_print",
    "echo": "__codora_print",
    "len": "__codora_len",
    "push": "__codora_push",
    "pop": "__codora_pop",
    "sort": "__codora_sort",
    "reverse": "__codora_reverse",
    "contains": "__codora_contains",
    "upper": "__codora_upper",
    "lower": "__codora_lower",
    "trim": "__codora_trim",
    "split": "__codora_split",
    "join": "__codora_join",
    "replace": "__codora_replace",
    "to_string": "__codora_to_string",
    "to_number": "__codora_to_number",
    "type_of": "__codora_type_of",
    "abs": "__codora_abs",
    "min": "__codora_min",
    "max": "__codora_max",
    "round": "__codora_round",
    "floor": "__codora_floor",
    "ceil": "__codora_ceil",
    "sqrt": "__codora_sqrt",
    "pow": "__codora_pow",
    "sleep": "__codora_sleep",
    "spawn": "__codora_spawn",
    "gather": "__codora_gather",
}

# A small runtime injected at the top of every compiled program so
# Codora's built-ins behave the same way in JS as they do in the
# Python interpreter (e.g. print() prints to the page, not just the
# JS console).
JS_RUNTIME = '''\
function __codora_print(...args) {
    const line = args.map(a => (a === null || a === undefined) ? "None" : (typeof a === "boolean" ? (a ? "True" : "False") : (Array.isArray(a) ? "[" + a.join(", ") + "]" : a))).join(" ");
    console.log(line);
    if (typeof document !== "undefined") {
        const out = document.getElementById("codora-output");
        if (out) {
            out.textContent += line + "\\n";
        }
    }
}
function __codora_len(x) { return x.length; }
function __codora_push(list, item) { list.push(item); return list; }

// ---- List utilities ----
function __codora_pop(list) {
    if (list.length === 0) throw new Error("Runtime error: pop() called on empty list");
    return list.pop();
}
function __codora_sort(list) { return [...list].sort((a, b) => a < b ? -1 : a > b ? 1 : 0); }
function __codora_reverse(x) {
    return (typeof x === "string") ? x.split("").reverse().join("") : [...x].reverse();
}
function __codora_contains(collection, item) {
    return (typeof collection === "string") ? collection.includes(item) : collection.includes(item);
}

// ---- String utilities ----
function __codora_upper(s) { return String(s).toUpperCase(); }
function __codora_lower(s) { return String(s).toLowerCase(); }
function __codora_trim(s) { return String(s).trim(); }
function __codora_split(s, sep) { return s.split(sep); }
function __codora_join(list, sep) { return list.map(x => __codora_to_string(x)).join(sep); }
function __codora_replace(s, oldVal, newVal) { return String(s).split(oldVal).join(newVal); }

// ---- Type conversion / introspection ----
function __codora_to_string(x) {
    if (x === null || x === undefined) return "None";
    if (typeof x === "boolean") return x ? "True" : "False";
    if (Array.isArray(x)) return "[" + x.map(__codora_to_string).join(", ") + "]";
    return String(x);
}
function __codora_to_number(x) {
    const n = Number(x);
    if (Number.isNaN(n)) throw new Error(`Runtime error: cannot convert ${x} to a number`);
    return n;
}
function __codora_type_of(x) {
    if (x === null || x === undefined) return "none";
    if (typeof x === "boolean") return "bool";
    if (typeof x === "number") return "number";
    if (typeof x === "string") return "string";
    if (Array.isArray(x)) return "list";
    if (typeof x === "function") return "function";
    return "unknown";
}

// ---- Math utilities ----
function __codora_abs(x) { return Math.abs(x); }
function __codora_min(...args) { return Array.isArray(args[0]) && args.length === 1 ? Math.min(...args[0]) : Math.min(...args); }
function __codora_max(...args) { return Array.isArray(args[0]) && args.length === 1 ? Math.max(...args[0]) : Math.max(...args); }
function __codora_round(x) { return Math.round(x); }
function __codora_floor(x) { return Math.floor(x); }
function __codora_ceil(x) { return Math.ceil(x); }
function __codora_sqrt(x) {
    if (x < 0) throw new Error("Runtime error: sqrt() of a negative number");
    return Math.sqrt(x);
}
function __codora_pow(x, y) { return Math.pow(x, y); }

// ---- Concurrency (async/await) ----
// JS has native async/await + an event loop, so Codora `async func` /
// `await` compile straight through to it — no VM/coroutine plumbing
// needed on this backend (unlike the Python interpreter, see
// src/vm.py and exec_AwaitNode in interpreter.py for why the
// tree-walker can't do this natively).
function __codora_sleep(seconds) { return new Promise(resolve => setTimeout(resolve, seconds * 1000)); }
function __codora_spawn(fn, ...args) { return Promise.resolve().then(() => fn(...args)); }
function __codora_gather(...tasks) { return Promise.all(tasks); }
'''


class CompileError(Exception):
    pass


class Compiler:
    def __init__(self):
        self.lines = []
        self.indent_level = 0

    def emit(self, code):
        self.lines.append(("    " * self.indent_level) + code)

    def compile_program(self, statements):
        self.lines = [JS_RUNTIME]
        # Function declarations (func/async func) get hoisted to top-level
        # JS functions; everything else (top-level `let`/expressions/etc.)
        # runs inside an async IIFE so top-level `await` (e.g. `let x =
        # await fetch_something()`) works even though this isn't loaded
        # as an ES module.
        func_defs = [s for s in statements if isinstance(s, FuncDefNode)]
        rest = [s for s in statements if not isinstance(s, FuncDefNode)]
        for stmt in func_defs:
            self.compile_stmt(stmt)
        self.emit("(async () => {")
        self.indent_level += 1
        for stmt in rest:
            self.compile_stmt(stmt)
        self.indent_level -= 1
        self.emit("})();")
        return "\n".join(self.lines)

    # ---- Statement compilation ----
    def compile_stmt(self, node):
        method_name = f"stmt_{type(node).__name__}"
        method = getattr(self, method_name, None)
        if method is None:
            raise CompileError(f"No JS codegen for statement type {type(node).__name__}")
        method(node)

    def stmt_VarAssignNode(self, node):
        value = self.compile_expr(node.value_node)
        # Codora doesn't distinguish first-assignment from reassignment
        # syntactically, so declare with `let` if unseen — JS is fine
        # re-declaring with `let` only once, so we always use a plain
        # assignment and rely on a var predeclared with `var` (hoisted,
        # redeclare-safe) to keep this simple and correct.
        self.emit(f"var {self._safe_name(node.name)} = {value};")

    def stmt_IfNode(self, node):
        cond = self.compile_expr(node.condition)
        self.emit(f"if ({cond}) {{")
        self.indent_level += 1
        for s in node.body:
            self.compile_stmt(s)
        self.indent_level -= 1
        if node.else_body is not None:
            self.emit("} else {")
            self.indent_level += 1
            for s in node.else_body:
                self.compile_stmt(s)
            self.indent_level -= 1
        self.emit("}")

    def stmt_WhileNode(self, node):
        cond = self.compile_expr(node.condition)
        self.emit(f"while ({cond}) {{")
        self.indent_level += 1
        for s in node.body:
            self.compile_stmt(s)
        self.indent_level -= 1
        self.emit("}")

    def stmt_ForNode(self, node):
        var = self._safe_name(node.var_name)
        if isinstance(node.iterable_node, RangeNode):
            start = self.compile_expr(node.iterable_node.start_node)
            end = self.compile_expr(node.iterable_node.end_node)
            self.emit(f"for (var {var} = {start}; {var} < {end}; {var}++) {{")
        else:
            iterable = self.compile_expr(node.iterable_node)
            self.emit(f"for (var {var} of {iterable}) {{")
        self.indent_level += 1
        for s in node.body:
            self.compile_stmt(s)
        self.indent_level -= 1
        self.emit("}")

    def stmt_FuncDefNode(self, node):
        params = ", ".join(self._safe_name(p) for p in node.params)
        prefix = "async " if node.is_async else ""
        self.emit(f"{prefix}function {self._safe_name(node.name)}({params}) {{")
        self.indent_level += 1
        for s in node.body:
            self.compile_stmt(s)
        self.indent_level -= 1
        self.emit("}")

    def stmt_ReturnNode(self, node):
        value = self.compile_expr(node.value_node)
        self.emit(f"return {value};")

    def stmt_BreakNode(self, node):
        self.emit("break;")

    def stmt_ContinueNode(self, node):
        self.emit("continue;")

    def stmt_IndexAssignNode(self, node):
        self.emit(self.compile_expr(node) + ";")

    # A bare expression used as a statement (e.g. a function call on
    # its own line, or a reassignment `x = x + 1` parsed as an
    # expression by the Codora grammar).
    def stmt_FuncCallNode(self, node):
        self.emit(self.compile_expr(node) + ";")

    def stmt_AwaitNode(self, node):
        self.emit(self.compile_expr(node) + ";")

    # ---- Expression compilation ----
    def compile_expr(self, node):
        method_name = f"expr_{type(node).__name__}"
        method = getattr(self, method_name, None)
        if method is None:
            raise CompileError(f"No JS codegen for expression type {type(node).__name__}")
        return method(node)

    def expr_NumberNode(self, node):
        return repr(node.value)

    def expr_StringNode(self, node):
        # json.dumps-style escaping without importing json, keep it simple:
        escaped = node.value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        return f'"{escaped}"'

    def expr_BooleanNode(self, node):
        return "true" if node.value else "false"

    def expr_NoneNode(self, node):
        return "null"

    def expr_VarAccessNode(self, node):
        return self._safe_name(node.name)

    def expr_VarAssignNode(self, node):
        # reassignment used as an expression (e.g. inside a for-loop body: i = i + 1)
        value = self.compile_expr(node.value_node)
        return f"({self._safe_name(node.name)} = {value})"

    def expr_BinOpNode(self, node):
        left = self.compile_expr(node.left)
        right = self.compile_expr(node.right)
        op = JS_OPS.get(node.op)
        if op is None:
            raise CompileError(f"No JS operator mapping for {node.op}")
        return f"({left} {op} {right})"

    def expr_UnaryOpNode(self, node):
        operand = self.compile_expr(node.operand)
        if node.op == TT_MINUS:
            return f"(-{operand})"
        if node.op == TT_NOT:
            return f"(!{operand})"
        raise CompileError(f"No JS operator mapping for unary {node.op}")

    def expr_AwaitNode(self, node):
        return f"(await {self.compile_expr(node.expr)})"

    def expr_ListNode(self, node):
        elements = ", ".join(self.compile_expr(e) for e in node.elements)
        return f"[{elements}]"

    def expr_IndexNode(self, node):
        collection = self.compile_expr(node.collection_node)
        index = self.compile_expr(node.index_node)
        return f"{collection}[{index}]"

    def expr_IndexAssignNode(self, node):
        collection = self.compile_expr(node.collection_node)
        index = self.compile_expr(node.index_node)
        value = self.compile_expr(node.value_node)
        return f"({collection}[{index}] = {value})"

    def expr_FuncCallNode(self, node):
        args = ", ".join(self.compile_expr(a) for a in node.args)
        name = BUILTIN_MAP.get(node.name, self._safe_name(node.name))
        call = f"{name}({args})"
        if node.name == "gather":
            # Codora semantics: gather() itself resolves to a plain list
            # (see interpreter.py/vm.py — no `await` needed at the call
            # site). JS's Promise.all needs an explicit await to do the
            # same, so the compiler adds it automatically here.
            return f"(await {call})"
        return call

    # ---- Helpers ----
    def _safe_name(self, name):
        # Avoid collisions with JS reserved words by prefixing if needed.
        JS_RESERVED = {
            "var", "let", "const", "function", "return", "if", "else",
            "while", "for", "in", "of", "class", "new", "this", "typeof",
            "delete", "void", "switch", "case", "break", "continue",
            "default", "try", "catch", "finally", "throw", "do",
            "instanceof", "yield", "await", "async", "export", "import",
        }
        if name in JS_RESERVED:
            return f"codora_{name}"
        return name


def compile_to_js(statements):
    return Compiler().compile_program(statements)
