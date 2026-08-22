# lexer.py
# The Lexer (Tokenizer) — Stage 1 of the language
#
# Job: take raw source code text and break it into a list of tokens.
# Example: "let x = 5" becomes tokens: LET, IDENT(x), EQUALS, NUMBER(5)

# ---- Token Types ----
TT_LET      = "LET"
TT_FUNC     = "FUNC"
TT_IF       = "IF"
TT_ELSE     = "ELSE"
TT_WHILE    = "WHILE"
TT_FOR      = "FOR"
TT_IN       = "IN"
TT_RETURN   = "RETURN"
TT_IDENT    = "IDENT"      # variable/function names
TT_NUMBER   = "NUMBER"
TT_STRING   = "STRING"
TT_PLUS     = "PLUS"
TT_MINUS    = "MINUS"
TT_MUL      = "MUL"
TT_DIV      = "DIV"
TT_MOD      = "MOD"        # %
TT_EQUALS   = "EQUALS"     # =
TT_EQEQ     = "EQEQ"       # ==
TT_NEQ      = "NEQ"        # !=
TT_LT       = "LT"         # <
TT_GT       = "GT"         # >
TT_LTE      = "LTE"        # <=
TT_GTE      = "GTE"        # >=
TT_DOTDOT   = "DOTDOT"     # ..
TT_LPAREN   = "LPAREN"     # (
TT_RPAREN   = "RPAREN"     # )
TT_LBRACE   = "LBRACE"     # {
TT_RBRACE   = "RBRACE"     # }
TT_LBRACKET = "LBRACKET"   # [
TT_RBRACKET = "RBRACKET"   # ]
TT_COMMA    = "COMMA"
TT_EOF      = "EOF"

# ---- Boolean / control-flow additions ----
TT_AND      = "AND"
TT_OR       = "OR"
TT_NOT      = "NOT"
TT_ELIF     = "ELIF"
TT_BREAK    = "BREAK"
TT_CONTINUE = "CONTINUE"

# ---- Concurrency additions (async/await) ----
TT_ASYNC    = "ASYNC"
TT_AWAIT    = "AWAIT"

# ---- Boolean / null literals ----
TT_TRUE     = "TRUE"
TT_FALSE    = "FALSE"
TT_NONE     = "NONE"

KEYWORDS = {
    "let": TT_LET,
    "func": TT_FUNC,
    "if": TT_IF,
    "elif": TT_ELIF,
    "else": TT_ELSE,
    "while": TT_WHILE,
    "for": TT_FOR,
    "in": TT_IN,
    "return": TT_RETURN,
    "and": TT_AND,
    "or": TT_OR,
    "not": TT_NOT,
    "break": TT_BREAK,
    "continue": TT_CONTINUE,
    "async": TT_ASYNC,
    "await": TT_AWAIT,
    "true": TT_TRUE,
    "false": TT_FALSE,
    "none": TT_NONE,
}


class Token:
    def __init__(self, type_, value=None):
        self.type = type_
        self.value = value

    def __repr__(self):
        if self.value is not None:
            return f"{self.type}:{self.value}"
        return f"{self.type}"


class Lexer:
    def __init__(self, text):
        self.text = text
        self.pos = 0
        self.current_char = self.text[self.pos] if self.text else None

    def advance(self):
        self.pos += 1
        if self.pos < len(self.text):
            self.current_char = self.text[self.pos]
        else:
            self.current_char = None

    def peek(self):
        peek_pos = self.pos + 1
        if peek_pos < len(self.text):
            return self.text[peek_pos]
        return None

    def tokenize(self):
        tokens = []

        while self.current_char is not None:
            ch = self.current_char

            # Skip whitespace
            if ch in " \t\n":
                self.advance()
                continue

            # Skip comments (// to end of line)
            if ch == "/" and self.peek() == "/":
                while self.current_char is not None and self.current_char != "\n":
                    self.advance()
                continue

            # Numbers
            if ch.isdigit():
                tokens.append(self._make_number())
                continue

            # Strings
            if ch == '"':
                tokens.append(self._make_string())
                continue

            # Identifiers / keywords
            if ch.isalpha() or ch == "_":
                tokens.append(self._make_identifier())
                continue

            # Two-character operators
            if ch == "=" and self.peek() == "=":
                self.advance(); self.advance()
                tokens.append(Token(TT_EQEQ))
                continue

            if ch == "!" and self.peek() == "=":
                self.advance(); self.advance()
                tokens.append(Token(TT_NEQ))
                continue

            if ch == "<" and self.peek() == "=":
                self.advance(); self.advance()
                tokens.append(Token(TT_LTE))
                continue

            if ch == ">" and self.peek() == "=":
                self.advance(); self.advance()
                tokens.append(Token(TT_GTE))
                continue

            if ch == "." and self.peek() == ".":
                self.advance(); self.advance()
                tokens.append(Token(TT_DOTDOT))
                continue

            # Single-character tokens
            simple_tokens = {
                "+": TT_PLUS,
                "-": TT_MINUS,
                "*": TT_MUL,
                "/": TT_DIV,
                "%": TT_MOD,
                "=": TT_EQUALS,
                "<": TT_LT,
                ">": TT_GT,
                "(": TT_LPAREN,
                ")": TT_RPAREN,
                "{": TT_LBRACE,
                "}": TT_RBRACE,
                "[": TT_LBRACKET,
                "]": TT_RBRACKET,
                ",": TT_COMMA,
            }
            if ch in simple_tokens:
                tokens.append(Token(simple_tokens[ch]))
                self.advance()
                continue

            raise Exception(f"Lexer error: unexpected character '{ch}' at position {self.pos}")

        tokens.append(Token(TT_EOF))
        return tokens

    def _make_number(self):
        result = ""
        dot_count = 0
        while self.current_char is not None and (self.current_char.isdigit() or self.current_char == "."):
            if self.current_char == ".":
                # Don't consume '.' as a decimal point if it's actually
                # the start of a '..' range operator (e.g. "0..5").
                if self.peek() == ".":
                    break
                dot_count += 1
                if dot_count > 1:
                    break
            result += self.current_char
            self.advance()
        if "." in result:
            return Token(TT_NUMBER, float(result))
        return Token(TT_NUMBER, int(result))

    def _make_string(self):
        self.advance()  # skip opening quote
        result = ""
        while self.current_char is not None and self.current_char != '"':
            result += self.current_char
            self.advance()
        self.advance()  # skip closing quote
        return Token(TT_STRING, result)

    def _make_identifier(self):
        result = ""
        while self.current_char is not None and (self.current_char.isalnum() or self.current_char == "_"):
            result += self.current_char
            self.advance()
        token_type = KEYWORDS.get(result, TT_IDENT)
        if token_type == TT_IDENT:
            return Token(TT_IDENT, result)
        return Token(token_type)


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
    lexer = Lexer(sample_code)
    for tok in lexer.tokenize():
        print(tok)
