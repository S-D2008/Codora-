# interpreter.py
# The Interpreter — Stage 3 of the language
#
# Job: walk through the AST produced by the parser and actually
# EXECUTE it — evaluate expressions, run statements, produce output.

import math

from lexer import (
    Lexer, TT_PLUS, TT_MINUS, TT_MUL, TT_DIV, TT_MOD,
    TT_EQEQ, TT_NEQ, TT_LT, TT_GT, TT_LTE, TT_GTE, TT_AND, TT_OR, TT_NOT,
)
from codora_parser import (
    Parser,
    NumberNode, StringNode, VarAccessNode, VarAssignNode,
    BinOpNode, UnaryOpNode, IfNode, FuncDefNode, FuncCallNode, ReturnNode,
    WhileNode, ForNode, RangeNode, ListNode, IndexNode, IndexAssignNode,
    BreakNode, ContinueNode, AwaitNode, BooleanNode, NoneNode,
)
from sandbox import Capabilities, SandboxError
from ai_models import AIModelRegistry
from ai_provider import NullAIProvider


# ---- Special signal used to unwind out of a function on `return` ----
class ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value


# ---- Special signals used to unwind out of a loop on break/continue ----
class BreakSignal(Exception):
    pass


class ContinueSignal(Exception):
    pass


# ---- A pending async result. The tree-walking interpreter has no
# real scheduler (see exec_AwaitNode), so a Task here is really just
# a thunk that runs synchronously the moment it's awaited or created.
# The VM (src/vm.py) has a real, non-blocking version of this same
# idea driven by src/eventloop.py. ----
class Task:
    def __init__(self, thunk):
        self._thunk = thunk
        self._done = False
        self._value = None

    def run_to_completion(self):
        if not self._done:
            self._value = self._thunk()
            self._done = True
        return self._value


# ---- Represents a user-defined function ----
class Function:
    def __init__(self, name, params, body, is_async=False):
        self.name = name
        self.params = params
        self.body = body
        self.is_async = is_async

    def __repr__(self):
        prefix = "async " if self.is_async else ""
        return f"<{prefix}function {self.name}>"


# ---- Environment: holds variables and functions in scope ----
class Environment:
    def __init__(self, parent=None):
        self.vars = {}
        self.parent = parent

    def get(self, name):
        if name in self.vars:
            return self.vars[name]
        if self.parent:
            return self.parent.get(name)
        raise Exception(f"Runtime error: undefined variable '{name}'")

    def set(self, name, value):
        self.vars[name] = value

    def assign_existing(self, name, value):
        # walk up scopes to find where the variable already exists
        env = self
        while env is not None:
            if name in env.vars:
                env.vars[name] = value
                return
            env = env.parent
        # not found anywhere -> treat as new local variable
        self.vars[name] = value


class Interpreter:
    def __init__(self, capabilities=None, ai_provider=None):
        self.global_env = Environment()
        self._browser_driver = None  # lazily created by browser_open()
        # Sandbox: what this script is allowed to touch. Defaults to
        # full access (ambient authority) to preserve today's behavior;
        # pass a restricted Capabilities object to sandbox untrusted code.
        self.capabilities = capabilities if capabilities is not None else Capabilities.allow_all()
        self.ai_models = AIModelRegistry()
        # Network AI provider for ai_ask() — see ai_provider.py. No
        # ambient network access: defaults to NullAIProvider, which
        # raises a clear error rather than silently calling out.
        self.ai_provider = ai_provider if ai_provider is not None else NullAIProvider()

    def run(self, statements):
        result = None
        for stmt in statements:
            result = self.execute(stmt, self.global_env)
        return result

    # ---- Dispatch ----
    def execute(self, node, env):
        method_name = f"exec_{type(node).__name__}"
        method = getattr(self, method_name, None)
        if method is None:
            raise Exception(f"No exec method for node type {type(node).__name__}")
        return method(node, env)

    # ---- Statement handlers ----
    def exec_VarAssignNode(self, node, env):
        value = self.execute(node.value_node, env)
        env.assign_existing(node.name, value)
        return value

    def exec_IfNode(self, node, env):
        condition = self.execute(node.condition, env)
        if self.is_truthy(condition):
            return self.exec_block(node.body, env)
        elif node.else_body is not None:
            return self.exec_block(node.else_body, env)
        return None

    def exec_block(self, statements, parent_env):
        block_env = Environment(parent=parent_env)
        result = None
        for stmt in statements:
            result = self.execute(stmt, block_env)
        return result

    def exec_FuncDefNode(self, node, env):
        func = Function(node.name, node.params, node.body, is_async=node.is_async)
        env.set(node.name, func)
        return func

    def exec_ReturnNode(self, node, env):
        value = self.execute(node.value_node, env)
        raise ReturnSignal(value)

    def exec_BreakNode(self, node, env):
        raise BreakSignal()

    def exec_ContinueNode(self, node, env):
        raise ContinueSignal()

    def exec_WhileNode(self, node, env):
        result = None
        while self.is_truthy(self.execute(node.condition, env)):
            try:
                result = self.exec_block(node.body, env)
            except BreakSignal:
                break
            except ContinueSignal:
                continue
        return result

    def exec_ForNode(self, node, env):
        iterable = self.execute(node.iterable_node, env)
        result = None
        for item in iterable:
            loop_env = Environment(parent=env)
            loop_env.set(node.var_name, item)
            try:
                result = self.exec_block(node.body, loop_env)
            except BreakSignal:
                break
            except ContinueSignal:
                continue
        return result

    def exec_RangeNode(self, node, env):
        start = self.execute(node.start_node, env)
        end = self.execute(node.end_node, env)
        return range(start, end)

    def exec_ListNode(self, node, env):
        return [self.execute(el, env) for el in node.elements]

    def exec_IndexNode(self, node, env):
        collection = self.execute(node.collection_node, env)
        index = self.execute(node.index_node, env)
        try:
            return collection[index]
        except (IndexError, TypeError, KeyError):
            raise Exception(f"Runtime error: index {index} out of range")

    def exec_IndexAssignNode(self, node, env):
        collection = self.execute(node.collection_node, env)
        index = self.execute(node.index_node, env)
        value = self.execute(node.value_node, env)
        try:
            collection[index] = value
        except (IndexError, TypeError):
            raise Exception(f"Runtime error: cannot assign to index {index}")
        return value

    # ---- Expression handlers ----
    def exec_NumberNode(self, node, env):
        return node.value

    def exec_StringNode(self, node, env):
        return node.value

    def exec_BooleanNode(self, node, env):
        return node.value

    def exec_NoneNode(self, node, env):
        return None

    def exec_VarAccessNode(self, node, env):
        return env.get(node.name)

    def exec_UnaryOpNode(self, node, env):
        value = self.execute(node.operand, env)
        if node.op == TT_MINUS:
            return -value
        if node.op == TT_NOT:
            return not self.is_truthy(value)
        raise Exception(f"Runtime error: unknown unary operator {node.op}")

    def exec_AwaitNode(self, node, env):
        # The tree-walking interpreter is synchronous end-to-end, so it
        # can't actually suspend a call mid-execution the way the VM's
        # coroutine frames can (see ROADMAP.md / src/vm.py). `await` here
        # just runs the expression to completion and unwraps the result.
        # Real concurrent scheduling only happens under `--vm`.
        value = self.execute(node.expr, env)
        if isinstance(value, Task):
            return value.run_to_completion()
        return value

    def exec_BinOpNode(self, node, env):
        # and / or short-circuit, so the right side must NOT be
        # evaluated eagerly like the other operators below.
        if node.op == TT_AND:
            left = self.execute(node.left, env)
            if not self.is_truthy(left):
                return left
            return self.execute(node.right, env)
        if node.op == TT_OR:
            left = self.execute(node.left, env)
            if self.is_truthy(left):
                return left
            return self.execute(node.right, env)

        left = self.execute(node.left, env)
        right = self.execute(node.right, env)

        if node.op == TT_PLUS:
            return left + right
        if node.op == TT_MINUS:
            return left - right
        if node.op == TT_MUL:
            return left * right
        if node.op == TT_DIV:
            return left / right
        if node.op == TT_MOD:
            return left % right
        if node.op == TT_EQEQ:
            return left == right
        if node.op == TT_NEQ:
            return left != right
        if node.op == TT_LT:
            return left < right
        if node.op == TT_GT:
            return left > right
        if node.op == TT_LTE:
            return left <= right
        if node.op == TT_GTE:
            return left >= right

        raise Exception(f"Runtime error: unknown operator {node.op}")

    def exec_FuncCallNode(self, node, env):
        # Built-in function: print (echo is a synonym — same behavior)
        if node.name == "print" or node.name == "echo":
            args = [self.execute(arg, env) for arg in node.args]
            print(*[self._codora_str(a) for a in args])
            return None

        # Built-in function: len
        if node.name == "len":
            args = [self.execute(arg, env) for arg in node.args]
            return len(args[0])

        # Built-in function: push (appends to a list, returns the list)
        if node.name == "push":
            args = [self.execute(arg, env) for arg in node.args]
            args[0].append(args[1])
            return args[0]

        # ---- List utilities ----

        # pop(list) -> removes and returns the last item
        if node.name == "pop":
            args = [self.execute(arg, env) for arg in node.args]
            if not args[0]:
                raise Exception("Runtime error: pop() called on empty list")
            return args[0].pop()

        # sort(list) -> returns a new sorted list (does not mutate the original)
        if node.name == "sort":
            args = [self.execute(arg, env) for arg in node.args]
            return sorted(args[0])

        # reverse(list) -> returns a new reversed list (does not mutate the original)
        if node.name == "reverse":
            args = [self.execute(arg, env) for arg in node.args]
            if isinstance(args[0], str):
                return args[0][::-1]
            return list(reversed(args[0]))

        # contains(list_or_string, item) -> True/False
        if node.name == "contains":
            args = [self.execute(arg, env) for arg in node.args]
            return args[1] in args[0]

        # ---- String utilities ----

        # upper(s) / lower(s)
        if node.name == "upper":
            args = [self.execute(arg, env) for arg in node.args]
            return str(args[0]).upper()
        if node.name == "lower":
            args = [self.execute(arg, env) for arg in node.args]
            return str(args[0]).lower()

        # trim(s) -> strips leading/trailing whitespace
        if node.name == "trim":
            args = [self.execute(arg, env) for arg in node.args]
            return str(args[0]).strip()

        # split(s, sep) -> list of strings
        if node.name == "split":
            args = [self.execute(arg, env) for arg in node.args]
            return args[0].split(args[1])

        # join(list, sep) -> string
        if node.name == "join":
            args = [self.execute(arg, env) for arg in node.args]
            return args[1].join(str(x) for x in args[0])

        # replace(s, old, new) -> string
        if node.name == "replace":
            args = [self.execute(arg, env) for arg in node.args]
            return str(args[0]).replace(args[1], args[2])

        # ---- Type conversion / introspection ----

        # to_string(x) -> string representation (matches Codora's own print() formatting)
        if node.name == "to_string":
            args = [self.execute(arg, env) for arg in node.args]
            return self._codora_str(args[0])

        # to_number(x) -> converts a string (or bool) to a number
        if node.name == "to_number":
            args = [self.execute(arg, env) for arg in node.args]
            try:
                val = args[0]
                if isinstance(val, bool):
                    return 1 if val else 0
                return float(val) if "." in str(val) else int(val)
            except (ValueError, TypeError):
                raise Exception(f"Runtime error: cannot convert {args[0]!r} to a number")

        # type_of(x) -> "number" | "string" | "list" | "bool" | "none" | "function"
        if node.name == "type_of":
            args = [self.execute(arg, env) for arg in node.args]
            val = args[0]
            if val is None:
                return "none"
            if isinstance(val, bool):
                return "bool"
            if isinstance(val, (int, float)):
                return "number"
            if isinstance(val, str):
                return "string"
            if isinstance(val, list):
                return "list"
            if isinstance(val, Function):
                return "function"
            return "unknown"

        # ---- Math utilities ----

        if node.name == "abs":
            args = [self.execute(arg, env) for arg in node.args]
            return abs(args[0])
        if node.name == "min":
            args = [self.execute(arg, env) for arg in node.args]
            return min(args[0]) if len(args) == 1 else min(args)
        if node.name == "max":
            args = [self.execute(arg, env) for arg in node.args]
            return max(args[0]) if len(args) == 1 else max(args)
        if node.name == "round":
            args = [self.execute(arg, env) for arg in node.args]
            # Python's round() uses banker's rounding (round-half-to-even),
            # but JS's Math.round() rounds half away from zero. Use
            # floor(x + 0.5) to match the JS compiler's behavior exactly.
            return math.floor(args[0] + 0.5)
        if node.name == "floor":
            args = [self.execute(arg, env) for arg in node.args]
            return math.floor(args[0])
        if node.name == "ceil":
            args = [self.execute(arg, env) for arg in node.args]
            return math.ceil(args[0])
        if node.name == "sqrt":
            args = [self.execute(arg, env) for arg in node.args]
            if args[0] < 0:
                raise Exception("Runtime error: sqrt() of a negative number")
            result = math.sqrt(args[0])
            # Match JS: Math.sqrt(81) is 9, not 9.0 — collapse whole results to int.
            return int(result) if result.is_integer() else result
        if node.name == "pow":
            args = [self.execute(arg, env) for arg in node.args]
            return args[0] ** args[1]

        # Built-in function: read_file (returns file contents as a string)
        if node.name == "read_file":
            args = [self.execute(arg, env) for arg in node.args]
            self.capabilities.check_read(args[0])
            try:
                with open(args[0], "r", encoding="utf-8") as f:
                    return f.read()
            except OSError as e:
                raise Exception(f"Runtime error: could not read file '{args[0]}': {e}")

        # Built-in function: write_file (writes a string to a file, overwriting it)
        if node.name == "write_file":
            args = [self.execute(arg, env) for arg in node.args]
            self.capabilities.check_write(args[0])
            try:
                with open(args[0], "w", encoding="utf-8") as f:
                    f.write(str(args[1]))
                return None
            except OSError as e:
                raise Exception(f"Runtime error: could not write file '{args[0]}': {e}")

        # Built-in function: append_file (adds a string to the end of a file)
        if node.name == "append_file":
            args = [self.execute(arg, env) for arg in node.args]
            self.capabilities.check_write(args[0])
            try:
                with open(args[0], "a", encoding="utf-8") as f:
                    f.write(str(args[1]))
                return None
            except OSError as e:
                raise Exception(f"Runtime error: could not append to file '{args[0]}': {e}")

        # ---- Concurrency built-ins (async/await) ----
        # sleep(seconds) -> a Task that, once awaited, has "waited"
        # (interpreter: resolves immediately, no real timer — use the
        # VM + event loop for actual non-blocking scheduling).
        if node.name == "sleep":
            args = [self.execute(arg, env) for arg in node.args]
            return Task(lambda: None)

        # spawn(func_name, args...) -> Task wrapping a call to an async func
        if node.name == "spawn":
            call_args = list(node.args)
            if not call_args:
                raise Exception("Runtime error: spawn() needs a function name")
            target_name_node = call_args[0]
            if not isinstance(target_name_node, VarAccessNode):
                raise Exception("Runtime error: spawn()'s first argument must be a function name")
            target = env.get(target_name_node.name)
            rest = call_args[1:]
            return Task(lambda: self.execute(FuncCallNode(target_name_node.name, rest), env))

        # gather(task1, task2, ...) -> list of resolved results
        if node.name == "gather":
            args = [self.execute(arg, env) for arg in node.args]
            return [a.run_to_completion() if isinstance(a, Task) else a for a in args]

        # ---- Built-in AI stdlib (src/ai_models.py) ----
        # Real, local, from-scratch models — no network, no API key.
        # See ai_models.py's module docstring for what "built-in AI"
        # honestly means here.
        if node.name == "ai_train_classifier":
            args = [self.execute(arg, env) for arg in node.args]
            self.ai_models.train_classifier(args[0], args[1], args[2])
            return None

        if node.name == "ai_classify":
            args = [self.execute(arg, env) for arg in node.args]
            return self.ai_models.classify(args[0], args[1])

        if node.name == "ai_train_text":
            args = [self.execute(arg, env) for arg in node.args]
            self.ai_models.train_text(args[0], args[1])
            return None

        if node.name == "ai_generate_text":
            args = [self.execute(arg, env) for arg in node.args]
            return self.ai_models.generate_text(args[0], args[1], args[2])

        # ---- Browser automation built-ins (require Selenium) ----

        # Built-in function: browser_open (opens a browser window and navigates to a URL)
        if node.name == "browser_open":
            args = [self.execute(arg, env) for arg in node.args]
            self._ensure_browser()
            self._browser_driver.get(args[0])
            return None

        # Built-in function: browser_click (clicks the first element matching a CSS selector)
        if node.name == "browser_click":
            args = [self.execute(arg, env) for arg in node.args]
            self._ensure_browser()
            element = self._browser_driver.find_element(self._selenium_by().CSS_SELECTOR, args[0])
            element.click()
            return None

        # Built-in function: browser_type (types text into an element matching a CSS selector)
        if node.name == "browser_type":
            args = [self.execute(arg, env) for arg in node.args]
            self._ensure_browser()
            element = self._browser_driver.find_element(self._selenium_by().CSS_SELECTOR, args[0])
            element.send_keys(args[1])
            return None

        # Built-in function: browser_get_text (returns the text content of an element)
        if node.name == "browser_get_text":
            args = [self.execute(arg, env) for arg in node.args]
            self._ensure_browser()
            element = self._browser_driver.find_element(self._selenium_by().CSS_SELECTOR, args[0])
            return element.text

        # Built-in function: browser_title (returns the current page title)
        if node.name == "browser_title":
            self._ensure_browser()
            return self._browser_driver.title

        # Built-in function: browser_close (closes the browser window)
        if node.name == "browser_close":
            if self._browser_driver is not None:
                self._browser_driver.quit()
                self._browser_driver = None
            return None

        func = env.get(node.name)
        if not isinstance(func, Function):
            raise Exception(f"Runtime error: '{node.name}' is not a function")

        if len(node.args) != len(func.params):
            raise Exception(
                f"Runtime error: '{func.name}' expects {len(func.params)} args, got {len(node.args)}"
            )

        call_env = Environment(parent=self.global_env)
        for param_name, arg_node in zip(func.params, node.args):
            call_env.set(param_name, self.execute(arg_node, env))

        try:
            result = None
            for stmt in func.body:
                result = self.execute(stmt, call_env)
            return None  # no explicit return -> None
        except ReturnSignal as ret:
            return ret.value

    # ---- Helpers ----
    def _codora_str(self, value):
        if value is None:
            return "None"
        if value is True:
            return "True"
        if value is False:
            return "False"
        if isinstance(value, list):
            return "[" + ", ".join(self._codora_str(v) for v in value) + "]"
        return str(value)

    def is_truthy(self, value):
        if value is None:
            return False
        if value is False:
            return False
        if value == 0:
            return False
        return True

    def _ensure_browser(self):
        if self._browser_driver is not None:
            return
        try:
            from selenium import webdriver
        except ImportError:
            raise Exception(
                "Runtime error: browser features need Selenium. "
                "Install it with: pip install selenium\n"
                "You also need a browser driver (e.g. Chrome + chromedriver, "
                "or Firefox + geckodriver) installed and on your PATH."
            )
        try:
            self._browser_driver = webdriver.Chrome()
        except Exception as e:
            raise Exception(
                f"Runtime error: could not start a browser session: {e}\n"
                "Make sure Chrome and a matching chromedriver are installed."
            )

    def _selenium_by(self):
        from selenium.webdriver.common.by import By
        return By


# ---- Convenience: run source code end-to-end ----
def run_code(source):
    tokens = Lexer(source).tokenize()
    ast = Parser(tokens).parse()
    interpreter = Interpreter()
    interpreter.run(ast)


# ---- Quick test when run directly ----
if __name__ == "__main__":
    sample_code = '''
    let x = 5
    let y = 10
    print(x + y)

    if x < y {
        print("x is smaller")
    } else {
        print("x is not smaller")
    }

    func add(a, b) {
        return a + b
    }

    let result = add(3, 4)
    print("3 + 4 =", result)
    '''
    run_code(sample_code)
