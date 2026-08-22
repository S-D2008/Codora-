# builtins_table.py
# Pure (no file I/O, no browser) stdlib built-ins as plain Python
# functions over already-evaluated argument lists. Used by the VM
# (src/vm.py) for CALL_BUILTIN. Kept separate from file I/O and
# concurrency built-ins, which need capabilities / the event loop and
# are wired up directly in vm.py.

import math


def codora_str(value):
    if value is None:
        return "None"
    if value is True:
        return "True"
    if value is False:
        return "False"
    if isinstance(value, list):
        return "[" + ", ".join(codora_str(v) for v in value) + "]"
    return str(value)


def _to_number(v):
    if isinstance(v, bool):
        return 1 if v else 0
    return float(v) if "." in str(v) else int(v)


PURE_BUILTINS = {
    "print": lambda args: (print(*[codora_str(a) for a in args]), None)[1],
    "echo": lambda args: (print(*[codora_str(a) for a in args]), None)[1],
    "len": lambda args: len(args[0]),
    "push": lambda args: (args[0].append(args[1]), args[0])[1],
    "pop": lambda args: args[0].pop() if args[0] else (_ for _ in ()).throw(
        Exception("Runtime error: pop() called on empty list")),
    "sort": lambda args: sorted(args[0]),
    "reverse": lambda args: args[0][::-1] if isinstance(args[0], str) else list(reversed(args[0])),
    "contains": lambda args: args[1] in args[0],
    "upper": lambda args: str(args[0]).upper(),
    "lower": lambda args: str(args[0]).lower(),
    "trim": lambda args: str(args[0]).strip(),
    "split": lambda args: args[0].split(args[1]),
    "join": lambda args: args[1].join(codora_str(x) for x in args[0]),
    "replace": lambda args: str(args[0]).replace(args[1], args[2]),
    "to_string": lambda args: codora_str(args[0]),
    "to_number": lambda args: _to_number(args[0]),
    "abs": lambda args: abs(args[0]),
    "min": lambda args: min(args[0]) if len(args) == 1 else min(args),
    "max": lambda args: max(args[0]) if len(args) == 1 else max(args),
    "round": lambda args: math.floor(args[0] + 0.5),
    "floor": lambda args: math.floor(args[0]),
    "ceil": lambda args: math.ceil(args[0]),
    "sqrt": lambda args: (int(math.sqrt(args[0])) if math.sqrt(args[0]).is_integer() else math.sqrt(args[0]))
        if args[0] >= 0 else (_ for _ in ()).throw(Exception("Runtime error: sqrt() of a negative number")),
    "pow": lambda args: args[0] ** args[1],
}


def type_of(value, is_function):
    if value is None:
        return "none"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "list"
    if is_function:
        return "function"
    return "unknown"
