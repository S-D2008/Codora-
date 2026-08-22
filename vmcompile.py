# vmcompile.py
# Phase 1 of ROADMAP.md — compiles the existing AST (same AST the
# tree-walking interpreter and the JS compiler already use) into
# Codora bytecode (see bytecode.py), instead of walking it directly.

from bytecode import Op, CodeObject
from codora_parser import (
    NumberNode, StringNode, VarAccessNode, VarAssignNode,
    BinOpNode, UnaryOpNode, IfNode, FuncDefNode, FuncCallNode, ReturnNode,
    WhileNode, ForNode, RangeNode, ListNode, IndexNode, IndexAssignNode,
    BreakNode, ContinueNode, AwaitNode, BooleanNode, NoneNode,
)
from lexer import TT_AND, TT_OR

# Built-in names the VM handles with CALL_BUILTIN instead of a real
# function lookup+call. Mirrors interpreter.py's built-in list.
BUILTIN_NAMES = {
    "print", "echo", "len", "push", "pop", "sort", "reverse", "contains",
    "upper", "lower", "trim", "split", "join", "replace",
    "to_string", "to_number", "type_of",
    "abs", "min", "max", "round", "floor", "ceil", "sqrt", "pow",
    "read_file", "write_file", "append_file",
    "sleep", "spawn", "gather",
    "ai_train_classifier", "ai_classify", "ai_train_text", "ai_generate_text",
}


class CompileError(Exception):
    pass


class _LoopCtx:
    def __init__(self, continue_target):
        self.continue_target = continue_target
        self.break_jumps = []  # instruction indices to patch to loop-end


class FunctionCompiler:
    """Compiles a single function body (or the top-level program) into one CodeObject."""

    def __init__(self, name, params, is_async=False):
        self.name = name
        self.params = params
        self.is_async = is_async
        self.instructions = []
        self.loop_stack = []

    def emit(self, op, arg=None):
        self.instructions.append([op, arg])
        return len(self.instructions) - 1

    def patch(self, index, target):
        self.instructions[index][1] = target

    def here(self):
        return len(self.instructions)

    def finish(self, implicit_return_pushed=False, ast_body=None):
        if not implicit_return_pushed:
            self.emit(Op.LOAD_CONST, None)
        self.emit(Op.RETURN)
        return CodeObject(self.name, self.params,
                           [tuple(i) for i in self.instructions], [],
                           is_async=self.is_async, ast_body=ast_body)

    # ---- Statements ----
    def compile_stmt(self, node):
        method = getattr(self, f"c_{type(node).__name__}", None)
        if method is not None:
            method(node)
            return
        # Fallback: this AST node only has an expression codegen method
        # (e.g. a bare function call or `list[0] = x` used as a
        # standalone statement) — compile it as an expression and
        # discard the pushed result so the stack stays balanced.
        expr_method = getattr(self, f"e_{type(node).__name__}", None)
        if expr_method is None:
            raise CompileError(f"No bytecode codegen for statement type {type(node).__name__}")
        expr_method(node)
        self.emit(Op.POP)

    def c_VarAssignNode(self, node):
        self.compile_expr(node.value_node)
        self.emit(Op.STORE_VAR, node.name)

    def c_ReturnNode(self, node):
        self.compile_expr(node.value_node)
        self.emit(Op.RETURN)

    def c_BreakNode(self, node):
        if not self.loop_stack:
            raise CompileError("break outside of a loop")
        idx = self.emit(Op.JUMP)
        self.loop_stack[-1].break_jumps.append(idx)

    def c_ContinueNode(self, node):
        if not self.loop_stack:
            raise CompileError("continue outside of a loop")
        self.emit(Op.JUMP, self.loop_stack[-1].continue_target)

    def c_IfNode(self, node):
        self.compile_expr(node.condition)
        jump_if_false = self.emit(Op.JUMP_IF_FALSE)
        for s in node.body:
            self.compile_stmt(s)
        if node.else_body is not None:
            jump_end = self.emit(Op.JUMP)
            self.patch(jump_if_false, self.here())
            for s in node.else_body:
                self.compile_stmt(s)
            self.patch(jump_end, self.here())
        else:
            self.patch(jump_if_false, self.here())

    def c_WhileNode(self, node):
        loop_start = self.here()
        self.compile_expr(node.condition)
        jump_if_false = self.emit(Op.JUMP_IF_FALSE)
        ctx = _LoopCtx(continue_target=loop_start)
        self.loop_stack.append(ctx)
        for s in node.body:
            self.compile_stmt(s)
        self.emit(Op.JUMP, loop_start)
        loop_end = self.here()
        self.patch(jump_if_false, loop_end)
        for j in ctx.break_jumps:
            self.patch(j, loop_end)
        self.loop_stack.pop()

    def c_ForNode(self, node):
        self.compile_expr(node.iterable_node)
        self.emit(Op.GET_ITER)
        loop_start = self.here()
        for_iter_idx = self.emit(Op.FOR_ITER)
        self.emit(Op.STORE_VAR, node.var_name)
        ctx = _LoopCtx(continue_target=loop_start)
        self.loop_stack.append(ctx)
        for s in node.body:
            self.compile_stmt(s)
        self.emit(Op.JUMP, loop_start)
        loop_end = self.here()
        self.patch(for_iter_idx, loop_end)
        for j in ctx.break_jumps:
            self.patch(j, loop_end)
        self.loop_stack.pop()

    def c_FuncDefNode(self, node):
        child = FunctionCompiler(node.name, node.params, is_async=node.is_async)
        for s in node.body:
            child.compile_stmt(s)
        code_obj = child.finish(ast_body=node.body)
        self.emit(Op.MAKE_FUNCTION, code_obj)
        self.emit(Op.STORE_VAR, node.name)

    # ---- Expressions ----
    def compile_expr(self, node):
        method = getattr(self, f"e_{type(node).__name__}", None)
        if method is None:
            raise CompileError(f"No bytecode codegen for expression type {type(node).__name__}")
        method(node)

    def e_NumberNode(self, node):
        self.emit(Op.LOAD_CONST, node.value)

    def e_StringNode(self, node):
        self.emit(Op.LOAD_CONST, node.value)

    def e_BooleanNode(self, node):
        self.emit(Op.LOAD_CONST, node.value)

    def e_NoneNode(self, node):
        self.emit(Op.LOAD_CONST, None)

    def e_VarAccessNode(self, node):
        self.emit(Op.LOAD_VAR, node.name)

    def e_VarAssignNode(self, node):
        # reassignment used as an expression
        self.compile_expr(node.value_node)
        self.emit(Op.DUP)
        self.emit(Op.STORE_VAR, node.name)

    def e_UnaryOpNode(self, node):
        self.compile_expr(node.operand)
        self.emit(Op.UNARY_OP, node.op)

    def e_BinOpNode(self, node):
        if node.op == TT_AND:
            self.compile_expr(node.left)
            self.emit(Op.DUP)
            jf = self.emit(Op.JUMP_IF_FALSE)
            self.emit(Op.POP)
            self.compile_expr(node.right)
            self.patch(jf, self.here())
            return
        if node.op == TT_OR:
            self.compile_expr(node.left)
            self.emit(Op.DUP)
            jt = self.emit(Op.JUMP_IF_TRUE)
            self.emit(Op.POP)
            self.compile_expr(node.right)
            self.patch(jt, self.here())
            return
        self.compile_expr(node.left)
        self.compile_expr(node.right)
        self.emit(Op.BINARY_OP, node.op)

    def e_RangeNode(self, node):
        self.compile_expr(node.start_node)
        self.compile_expr(node.end_node)
        self.emit(Op.MAKE_RANGE)

    def e_ListNode(self, node):
        for el in node.elements:
            self.compile_expr(el)
        self.emit(Op.BUILD_LIST, len(node.elements))

    def e_IndexNode(self, node):
        self.compile_expr(node.collection_node)
        self.compile_expr(node.index_node)
        self.emit(Op.INDEX_GET)

    def e_IndexAssignNode(self, node):
        self.compile_expr(node.collection_node)
        self.compile_expr(node.index_node)
        self.compile_expr(node.value_node)
        self.emit(Op.INDEX_SET)

    def e_AwaitNode(self, node):
        self.compile_expr(node.expr)
        self.emit(Op.AWAIT)

    def e_FuncCallNode(self, node):
        if node.name == "spawn":
            # spawn(func_name, args...) needs the function's *name*
            # (as a string) at runtime, not its value, so the VM can
            # start a fresh coroutine for it. Special-cased like the
            # interpreter's version.
            if not node.args or not isinstance(node.args[0], VarAccessNode):
                raise CompileError("spawn()'s first argument must be a function name")
            self.emit(Op.LOAD_CONST, node.args[0].name)
            for a in node.args[1:]:
                self.compile_expr(a)
            self.emit(Op.CALL_BUILTIN, ("spawn", len(node.args)))
            return
        for a in node.args:
            self.compile_expr(a)
        if node.name in BUILTIN_NAMES:
            self.emit(Op.CALL_BUILTIN, (node.name, len(node.args)))
        else:
            self.emit(Op.LOAD_VAR, node.name)
            self.emit(Op.CALL_FUNCTION, len(node.args))


def compile_program(statements):
    top = FunctionCompiler("<module>", [])
    # A bare function call as the very last top-level statement (the
    # common `main()` pattern) is left on the stack instead of popped,
    # so run.py can pick up a returned Task and drive it on the event
    # loop without the script needing an explicit run_event_loop() call.
    last_is_bare_call = bool(statements) and isinstance(statements[-1], FuncCallNode)
    body = statements[:-1] if last_is_bare_call else statements
    for stmt in body:
        top.compile_stmt(stmt)
    if last_is_bare_call:
        top.compile_expr(statements[-1])
    return top.finish(implicit_return_pushed=last_is_bare_call)
