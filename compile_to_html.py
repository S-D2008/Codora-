#!/usr/bin/env python3
# compile_to_html.py — turns a .cd file into a standalone .html
# page that runs in any web browser, no installation required.
#
# Usage:
#   python3 compile_to_html.py yourfile.cd
#   -> produces yourfile.html
#
# Open the resulting .html file directly in any browser (Chrome,
# Firefox, Safari, Edge) and the Codora program runs as real
# JavaScript, right there on the page.

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from lexer import Lexer
from codora_parser import Parser
from compiler import compile_to_js, CompileError

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Codora — {title}</title>
<style>
    body {{
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        background: #1e1e1e;
        color: #d4d4d4;
        margin: 0;
        padding: 2rem;
    }}
    h1 {{
        color: #4ec9b0;
        font-size: 1.2rem;
        margin-bottom: 1rem;
    }}
    #codora-output {{
        background: #111;
        border: 1px solid #333;
        border-radius: 6px;
        padding: 1rem;
        white-space: pre-wrap;
        font-family: "SF Mono", Consolas, monospace;
        font-size: 0.95rem;
        min-height: 100px;
    }}
</style>
</head>
<body>
<h1>Codora program: {title}</h1>
<div id="codora-output"></div>
<script>
{js_code}
</script>
</body>
</html>
"""


def compile_file(codora_path):
    if not os.path.isfile(codora_path):
        print(f"Error: file not found: {codora_path}")
        sys.exit(1)

    with open(codora_path, "r", encoding="utf-8") as f:
        source = f.read()

    try:
        tokens = Lexer(source).tokenize()
        ast = Parser(tokens).parse()
        js_code = compile_to_js(ast)
    except CompileError as e:
        print(f"Compile error: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)

    title = os.path.basename(codora_path)
    html = HTML_TEMPLATE.format(title=title, js_code=js_code)

    html_path = os.path.splitext(codora_path)[0] + ".html"
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"Compiled {codora_path} -> {html_path}")
    print(f"Open {html_path} in any web browser to run it.")


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 compile_to_html.py <file.cd>")
        sys.exit(1)
    compile_file(sys.argv[1])


if __name__ == "__main__":
    main()
