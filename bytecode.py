# bytecode.py
# Phase 1 of ROADMAP.md — the instruction set for the Codora bytecode VM.
#
# Stack-based (like CPython's or Lua's bytecode) rather than
# register-based: simpler to compile to and simpler to execute
# correctly, per the roadmap's own reasoning.

class Op:
    LOAD_CONST     = "LOAD_CONST"      # push consts[arg]
    LOAD_VAR       = "LOAD_VAR"        # push value of local/global named arg
    STORE_VAR      = "STORE_VAR"       # pop -> store into local/global named arg
    POP            = "POP"             # discard top of stack
    DUP            = "DUP"             # duplicate top of stack

    BINARY_OP      = "BINARY_OP"       # pop b, pop a, push a op b   (arg = op token)
    UNARY_OP       = "UNARY_OP"        # pop a, push op a            (arg = op token)

    JUMP           = "JUMP"            # arg = absolute instruction index
    JUMP_IF_FALSE  = "JUMP_IF_FALSE"   # pop; if falsy, jump to arg
    JUMP_IF_TRUE   = "JUMP_IF_TRUE"    # pop; if truthy, jump to arg (short-circuit and/or)

    BUILD_LIST     = "BUILD_LIST"      # pop arg items, push list
    INDEX_GET      = "INDEX_GET"       # pop index, pop collection, push collection[index]
    INDEX_SET      = "INDEX_SET"       # pop value, pop index, pop collection; collection[index]=value; push value

    MAKE_RANGE     = "MAKE_RANGE"      # pop end, pop start, push range(start, end)

    CALL_BUILTIN   = "CALL_BUILTIN"    # arg = (name, argcount); pops argcount, pushes result
    CALL_FUNCTION  = "CALL_FUNCTION"   # arg = argcount; pops function + args, pushes result
    MAKE_FUNCTION  = "MAKE_FUNCTION"   # arg = CodeObject; push a Function value, store under its name

    RETURN         = "RETURN"          # pop value, unwind current frame with it
    HALT           = "HALT"            # stop the program

    GET_ITER       = "GET_ITER"        # pop iterable, push an internal iterator marker
    FOR_ITER       = "FOR_ITER"        # peek iterator; push next value, or jump to arg if exhausted
    END_ITER       = "END_ITER"        # pop the iterator marker (loop finished normally)

    # break/continue are resolved to plain JUMPs at compile time (the
    # compiler tracks the current loop's break/continue targets on a
    # stack) rather than needing dedicated runtime opcodes.

    AWAIT          = "AWAIT"           # pop a Task; suspend this frame until it resolves, then push result


class CodeObject:
    """
    Compiled bytecode for one function (or the top-level program).
    instructions: list of (opcode, arg) tuples.
    ast_body: the original list of statement AST nodes for this
    function, kept around only so jit.py can re-emit a function
    straight from AST -> Python source without re-parsing/decompiling
    bytecode. The VM's bytecode loop never looks at this field.
    """
    def __init__(self, name, params, instructions, consts, is_async=False, ast_body=None):
        self.name = name
        self.params = params
        self.instructions = instructions
        self.consts = consts
        self.is_async = is_async
        self.ast_body = ast_body

    def __repr__(self):
        return f"<code {self.name}({', '.join(self.params)}) {len(self.instructions)} instrs>"

    def dis(self):
        """Human-readable disassembly, useful for debugging/teaching."""
        lines = [f"# {self.name}({', '.join(self.params)}){' [async]' if self.is_async else ''}"]
        for i, (op, arg) in enumerate(self.instructions):
            lines.append(f"{i:4d}  {op:<16} {arg if arg is not None else ''}")
        return "\n".join(lines)
