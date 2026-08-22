# codora_parser.py
# The Parser — Stage 2 of the language
#
# Job: take the list of tokens from the lexer and build an AST
# (Abstract Syntax Tree) — a structured representation of what
# the code actually MEANS, not just what characters it contains.

from lexer import (
    Lexer, Token,
    TT_LET, TT_FUNC, TT_IF, TT_ELIF, TT_ELSE, TT_WHILE, TT_FOR, TT_IN, TT_RETURN,
    TT_IDENT, TT_NUMBER, TT_STRING,
    TT_PLUS, TT_MINUS, TT_MUL, TT_DIV, TT_MOD,
    TT_EQUALS, TT_EQEQ, TT_NEQ, TT_LT, TT_GT, TT_LTE, TT_GTE, TT_DOTDOT,
    TT_LPAREN, TT_RPAREN, TT_LBRACE, TT_RBRACE,
    TT_LBRACKET, TT_RBRACKET,
    TT_COMMA, TT_EOF,
    TT_AND, TT_OR, TT_NOT, TT_BREAK, TT_CONTINUE,
    TT_ASYNC, TT_AWAIT, TT_TRUE, TT_FALSE, TT_NONE,
)


# ---- AST Node types ----
# Each node is a simple class that holds the pieces of that construct.

class NumberNode:
    def __init__(self, value):
        self.value = value
    def __repr__(self):
        return f"Number({self.value})"

class StringNode:
    def __init__(self, value):
        self.value = value
    def __repr__(self):
        return f"String({self.value!r})"

class VarAccessNode:
    def __init__(self, name):
        self.name = name
    def __repr__(self):
        return f"Var({self.name})"

class VarAssignNode:
    def __init__(self, name, value_node):
        self.name = name
        self.value_node = value_node
    def __repr__(self):
        return f"Assign({self.name} = {self.value_node})"

class BinOpNode:
    def __init__(self, left, op, right):
        self.left = left
        self.op = op
        self.right = right
    def __repr__(self):
        return f"({self.left} {self.op} {self.right})"

class UnaryOpNode:
    """Prefix operator: -x  or  not x"""
    def __init__(self, op, operand):
        self.op = op
        self.operand = operand
    def __repr__(self):
        return f"({self.op} {self.operand})"

class IfNode:
    def __init__(self, condition, body, else_body=None):
        self.condition = condition
        self.body = body
        self.else_body = else_body
    def __repr__(self):
        return f"If({self.condition}) {{{self.body}}} else {{{self.else_body}}}"

class FuncDefNode:
    def __init__(self, name, params, body, is_async=False):
        self.name = name
        self.params = params
        self.body = body
        self.is_async = is_async
    def __repr__(self):
        prefix = "async " if self.is_async else ""
        return f"{prefix}Func({self.name}, {self.params}) {{{self.body}}}"

class FuncCallNode:
    def __init__(self, name, args):
        self.name = name
        self.args = args
    def __repr__(self):
        return f"Call({self.name}, {self.args})"

class AwaitNode:
    def __init__(self, expr):
        self.expr = expr
    def __repr__(self):
        return f"Await({self.expr})"

class ReturnNode:
    def __init__(self, value_node):
        self.value_node = value_node
    def __repr__(self):
        return f"Return({self.value_node})"

class WhileNode:
    def __init__(self, condition, body):
        self.condition = condition
        self.body = body
    def __repr__(self):
        return f"While({self.condition}) {{{self.body}}}"

class ForNode:
    def __init__(self, var_name, iterable_node, body):
        self.var_name = var_name
        self.iterable_node = iterable_node
        self.body = body
    def __repr__(self):
        return f"For({self.var_name} in {self.iterable_node}) {{{self.body}}}"

class RangeNode:
    def __init__(self, start_node, end_node):
        self.start_node = start_node
        self.end_node = end_node
    def __repr__(self):
        return f"Range({self.start_node}..{self.end_node})"

class ListNode:
    def __init__(self, elements):
        self.elements = elements
    def __repr__(self):
        return f"List({self.elements})"

class IndexNode:
    def __init__(self, collection_node, index_node):
        self.collection_node = collection_node
        self.index_node = index_node
    def __repr__(self):
        return f"Index({self.collection_node}[{self.index_node}])"

class IndexAssignNode:
    def __init__(self, collection_node, index_node, value_node):
        self.collection_node = collection_node
        self.index_node = index_node
        self.value_node = value_node
    def __repr__(self):
        return f"IndexAssign({self.collection_node}[{self.index_node}] = {self.value_node})"

class BooleanNode:
    def __init__(self, value):
        self.value = value
    def __repr__(self):
        return f"Bool({self.value})"

class NoneNode:
    def __repr__(self):
        return "None"

class BreakNode:
    def __repr__(self):
        return "Break()"

class ContinueNode:
    def __repr__(self):
        return "Continue()"


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0
        self.current_token = self.tokens[self.pos]

    def advance(self):
        self.pos += 1
        if self.pos < len(self.tokens):
            self.current_token = self.tokens[self.pos]
        return self.current_token

    def expect(self, token_type):
        if self.current_token.type != token_type:
            raise Exception(
                f"Parser error: expected {token_type}, got {self.current_token.type}"
            )
        tok = self.current_token
        self.advance()
        return tok

    # ---- Entry point ----
    def parse(self):
        statements = []
        while self.current_token.type != TT_EOF:
            statements.append(self.statement())
        return statements

    # ---- Statements ----
    def statement(self):
        tok = self.current_token

        if tok.type == TT_LET:
            return self.let_statement()
        if tok.type == TT_IF:
            return self.if_statement()
        if tok.type == TT_WHILE:
            return self.while_statement()
        if tok.type == TT_FOR:
            return self.for_statement()
        if tok.type == TT_FUNC:
            return self.func_def(is_async=False)
        if tok.type == TT_ASYNC:
            self.advance()
            return self.func_def(is_async=True)
        if tok.type == TT_RETURN:
            return self.return_statement()
        if tok.type == TT_BREAK:
            self.advance()
            return BreakNode()
        if tok.type == TT_CONTINUE:
            self.advance()
            return ContinueNode()

        # otherwise it's an expression statement (e.g. a function call, or assignment)
        return self.expression()

    def let_statement(self):
        self.expect(TT_LET)
        name = self.expect(TT_IDENT).value
        self.expect(TT_EQUALS)
        value = self.expression()
        return VarAssignNode(name, value)

    def block(self):
        self.expect(TT_LBRACE)
        statements = []
        while self.current_token.type != TT_RBRACE:
            statements.append(self.statement())
        self.expect(TT_RBRACE)
        return statements

    def if_statement(self):
        self.expect(TT_IF)
        condition = self.expression()
        body = self.block()
        else_body = None
        if self.current_token.type == TT_ELIF:
            # desugar `elif` into a nested if inside the else-branch,
            # by rewriting the current ELIF token to IF in place and
            # recursing into if_statement() again.
            self.current_token.type = TT_IF
            else_body = [self.if_statement()]
        elif self.current_token.type == TT_ELSE:
            self.advance()
            else_body = self.block()
        return IfNode(condition, body, else_body)

    def while_statement(self):
        self.expect(TT_WHILE)
        condition = self.expression()
        body = self.block()
        return WhileNode(condition, body)

    def for_statement(self):
        self.expect(TT_FOR)
        var_name = self.expect(TT_IDENT).value
        self.expect(TT_IN)
        iterable = self.expression()
        body = self.block()
        return ForNode(var_name, iterable, body)

    def func_def(self, is_async=False):
        self.expect(TT_FUNC)
        name = self.expect(TT_IDENT).value
        self.expect(TT_LPAREN)
        params = []
        if self.current_token.type != TT_RPAREN:
            params.append(self.expect(TT_IDENT).value)
            while self.current_token.type == TT_COMMA:
                self.advance()
                params.append(self.expect(TT_IDENT).value)
        self.expect(TT_RPAREN)
        body = self.block()
        return FuncDefNode(name, params, body, is_async=is_async)

    def return_statement(self):
        self.expect(TT_RETURN)
        value = self.expression()
        return ReturnNode(value)

    # ---- Expressions (with precedence climbing, lowest to highest) ----
    # or  <  and  <  not  <  comparison  <  range  <  additive  <  term  <  unary  <  factor/atom
    def expression(self):
        return self.or_expr()

    def or_expr(self):
        left = self.and_expr()
        while self.current_token.type == TT_OR:
            self.advance()
            right = self.and_expr()
            left = BinOpNode(left, TT_OR, right)
        return left

    def and_expr(self):
        left = self.not_expr()
        while self.current_token.type == TT_AND:
            self.advance()
            right = self.not_expr()
            left = BinOpNode(left, TT_AND, right)
        return left

    def not_expr(self):
        if self.current_token.type == TT_NOT:
            self.advance()
            operand = self.not_expr()
            return UnaryOpNode(TT_NOT, operand)
        return self.comparison()

    def comparison(self):
        left = self.range_expr()
        while self.current_token.type in (TT_EQEQ, TT_NEQ, TT_LT, TT_GT, TT_LTE, TT_GTE):
            op = self.current_token.type
            self.advance()
            right = self.range_expr()
            left = BinOpNode(left, op, right)
        return left

    def range_expr(self):
        # ranges: start..end (e.g. 0..5)
        left = self.additive()
        if self.current_token.type == TT_DOTDOT:
            self.advance()
            right = self.additive()
            return RangeNode(left, right)
        return left

    def additive(self):
        left = self.term()
        while self.current_token.type in (TT_PLUS, TT_MINUS):
            op = self.current_token.type
            self.advance()
            right = self.term()
            left = BinOpNode(left, op, right)
        return left

    def term(self):
        left = self.unary()
        while self.current_token.type in (TT_MUL, TT_DIV, TT_MOD):
            op = self.current_token.type
            self.advance()
            right = self.unary()
            left = BinOpNode(left, op, right)
        return left

    def unary(self):
        if self.current_token.type == TT_MINUS:
            self.advance()
            operand = self.unary()
            return UnaryOpNode(TT_MINUS, operand)
        return self.factor()

    def factor(self):
        node = self.atom()

        # allow chained indexing: name[0], name[0][1], etc.
        while self.current_token.type == TT_LBRACKET:
            self.advance()
            index = self.expression()
            self.expect(TT_RBRACKET)

            # index assignment: name[0] = value
            if self.current_token.type == TT_EQUALS:
                self.advance()
                value = self.expression()
                return IndexAssignNode(node, index, value)

            node = IndexNode(node, index)

        return node

    def atom(self):
        tok = self.current_token

        if tok.type == TT_AWAIT:
            self.advance()
            return AwaitNode(self.unary())

        if tok.type == TT_TRUE:
            self.advance()
            return BooleanNode(True)

        if tok.type == TT_FALSE:
            self.advance()
            return BooleanNode(False)

        if tok.type == TT_NONE:
            self.advance()
            return NoneNode()

        if tok.type == TT_NUMBER:
            self.advance()
            return NumberNode(tok.value)

        if tok.type == TT_STRING:
            self.advance()
            return StringNode(tok.value)

        if tok.type == TT_LBRACKET:
            self.advance()
            elements = []
            if self.current_token.type != TT_RBRACKET:
                elements.append(self.expression())
                while self.current_token.type == TT_COMMA:
                    self.advance()
                    elements.append(self.expression())
            self.expect(TT_RBRACKET)
            return ListNode(elements)

        if tok.type == TT_LPAREN:
            self.advance()
            expr = self.expression()
            self.expect(TT_RPAREN)
            return expr

        if tok.type == TT_IDENT:
            name = tok.value
            self.advance()

            # function call: name(args)
            if self.current_token.type == TT_LPAREN:
                self.advance()
                args = []
                if self.current_token.type != TT_RPAREN:
                    args.append(self.expression())
                    while self.current_token.type == TT_COMMA:
                        self.advance()
                        args.append(self.expression())
                self.expect(TT_RPAREN)
                return FuncCallNode(name, args)

            # reassignment: name = expr
            if self.current_token.type == TT_EQUALS:
                self.advance()
                value = self.expression()
                return VarAssignNode(name, value)

            return VarAccessNode(name)

        raise Exception(f"Parser error: unexpected token {tok}")


# ---- Quick test when run directly ----
if __name__ == "__main__":
    sample_code = '''
    let x = 5
    let y = 10
    print(x + y)

    if x < y {
        print("x is smaller")
    }
    '''
    tokens = Lexer(sample_code).tokenize()
    ast = Parser(tokens).parse()
    for node in ast:
        print(node)
