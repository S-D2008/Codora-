# Codora Grammar (EBNF)

This is the formal grammar for Codora, derived directly from
`src/codora_parser.py` (the source of truth — if this doc and the
parser ever disagree, the parser wins until this doc is updated).

Notation: `|` = alternatives, `[...]` = optional, `{...}` = zero or
more repetitions, `'...'` = literal token.

```ebnf
program        = { statement } ;

statement      = let_stmt
               | if_stmt
               | while_stmt
               | for_stmt
               | func_def
               | return_stmt
               | 'break'
               | 'continue'
               | expression ;

let_stmt       = 'let' IDENT '=' expression ;

if_stmt        = 'if' expression block
                 [ 'elif' expression block ]     (* desugars to nested if/else *)
                 [ 'else' block ] ;

while_stmt     = 'while' expression block ;

for_stmt       = 'for' IDENT 'in' expression block ;

func_def       = [ 'async' ] 'func' IDENT '(' [ param_list ] ')' block ;
param_list     = IDENT { ',' IDENT } ;

return_stmt    = 'return' expression ;

block          = '{' { statement } '}' ;

(* ---- Expressions, lowest to highest precedence ---- *)

expression     = or_expr ;

or_expr        = and_expr { 'or' and_expr } ;

and_expr       = not_expr { 'and' not_expr } ;

not_expr       = 'not' not_expr | comparison ;

comparison     = range_expr { comp_op range_expr } ;
comp_op        = '==' | '!=' | '<' | '>' | '<=' | '>=' ;

range_expr     = additive [ '..' additive ] ;

additive       = term { ( '+' | '-' ) term } ;

term           = unary { ( '*' | '/' | '%' ) unary } ;

unary          = '-' unary | factor ;

factor         = atom { '[' expression ']' [ '=' expression ] } ;
               (* trailing '[' expr ']' = index; followed by '=' expr = index assignment *)

atom           = 'await' unary
               | 'true' | 'false' | 'none'
               | NUMBER
               | STRING
               | list_literal
               | '(' expression ')'
               | IDENT [ call_or_assign ] ;

call_or_assign = '(' [ arg_list ] ')'      (* function call *)
               | '=' expression ;          (* reassignment *)

arg_list       = expression { ',' expression } ;

list_literal   = '[' [ expression { ',' expression } ] ']' ;

(* ---- Lexical tokens ---- *)

IDENT          = letter { letter | digit | '_' } ;
NUMBER         = digit { digit } [ '.' digit { digit } ] ;
STRING         = '"' { any_char_except_quote } '"' ;
COMMENT        = '//' { any_char } newline ;   (* discarded by the lexer *)
```

## Notes on current semantics

- **Boolean operators short-circuit**: `and`/`or` don't evaluate their
  right side unless needed, matching Python/JS. `and`/`or` return one
  of their two operand *values* (not necessarily `true`/`false`),
  again matching Python: `0 or "x"` is `"x"`.
- **`elif` is sugar**, not a distinct AST node — the parser rewrites
  it into a nested `if` inside the `else` branch at parse time, so
  every backend (interpreter/VM/JS) only ever has to handle plain
  `if`/`else`.
- **`break`/`continue`** are only valid inside `while`/`for` bodies;
  the bytecode compiler (`src/vmcompile.py`) raises a compile error if
  used outside a loop. The tree-walking interpreter enforces this at
  runtime instead (an unhandled `BreakSignal`/`ContinueSignal`
  propagates as an error).
- **`async func` / `await`** — see `ROADMAP.md`'s "Concurrency" section
  for how this behaves differently across the three backends: real
  coroutine suspension in the VM, native `async`/`await` in the JS
  backend, and a synchronous same-behavior-but-no-real-concurrency
  fallback in the tree-walking interpreter.
- **Assignment is expression-level, not statement-level** — `x = 5`
  and `list[0] = 5` are parsed inside `atom`/`factor`, which is why
  they can appear as a standalone expression-statement.
- **Blocks create a new scope** in the tree-walking interpreter
  (`Environment(parent=...)`), so `if`/`while`/`for` bodies can shadow
  outer variables. **The bytecode VM does not** — all of a function's
  locals live in one flat dict per call frame, regardless of block
  nesting. This is a real (if usually invisible) difference between
  the two backends; see "Known gaps" below.
- **Functions are not closures** — in both the interpreter and the VM,
  a function call's scope only sees its own locals/params plus
  *globals*, never the enclosing scope it was defined in. Nested/inner
  functions can't capture outer local variables.

## Known gaps vs. this grammar (not yet implemented)

- String indexing/slicing (indexing only works on lists today)
- Dictionaries/maps
- Comments other than `//` (no block comments)
- Multi-line statements / semicolons as separators
- Closures (see above)
- True block-level scoping in the bytecode VM (see above) — the
  interpreter has it, the VM doesn't yet
- `%` (modulo) in the WASM prototype backend (`src/wasm_compiler.py`)
  — WASM has no native `f64` remainder instruction; not yet emulated
- Actor-based concurrency, or any concurrency model beyond
  single-threaded async/await (see `ROADMAP.md`)
