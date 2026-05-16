from flask import Flask, request, jsonify, render_template
import re

app = Flask(__name__)

# ─────────────────────────────────────────────
#  TOKEN DEFINITIONS & CLASSES
# ─────────────────────────────────────────────
KEYWORDS = {"int", "float", "double", "char", "string", "bool", "if", "else", "while", "for", "return", "void", "true", "false"}
TYPE_KEYWORDS = {"int", "float", "double", "char", "string", "bool", "void"}

class Token:
    # Initialize a token with its type and value
    def __init__(self, token_type: str, value: str):
        self.type = token_type
        self.value = value

class LexicalAnalyzer:
    _TOKEN_RE = re.compile(
        r'(?P<FLOAT>    \d+\.\d+ )'
        r'|(?P<NUMBER>  \d+ )'
        r'|(?P<STRING>  "(?:[^"\\]|\\.)*" )'
        r'|(?P<OP2>     ==|!=|<=|>=|&&|\|\| )'
        r'|(?P<OP1>     [+\-*/=<>!] )'
        r'|(?P<SYMBOL>  [;(){},\[\]] )'
        r'|(?P<ID>      [A-Za-z_][A-Za-z0-9_]* )'
        r'|(?P<SPACE>   \s+ )'
        r'|(?P<UNKNOWN> . )', re.VERBOSE
    )

    # Tokenize source code into a list of token lines
    def tokenize(self, source: str) :
        all_lines = []
        for line in source.splitlines():
            stripped = line.strip()
            if not stripped: continue
            tokens = []
            for m in self._TOKEN_RE.finditer(stripped):
                kind, value = m.lastgroup, m.group()
                if kind == "SPACE": continue
                elif kind == "FLOAT": tokens.append(Token("FLOAT", value))
                elif kind == "NUMBER": tokens.append(Token("NUMBER", value))
                elif kind == "STRING": tokens.append(Token("STRING", value))
                elif kind in ("OP2", "OP1"): tokens.append(Token("OPERATOR", value))
                elif kind == "SYMBOL": tokens.append(Token("SYMBOL", value))
                elif kind == "ID":
                    tokens.append(Token("KEYWORD" if value in KEYWORDS else "IDENTIFIER", value))
                else: tokens.append(Token("UNKNOWN", value))
            all_lines.append(tokens)
        return all_lines

class SyntaxError_(Exception): pass

class Parser:
    # Initialize parser with a list of tokens
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    # Return the current token without advancing the position
    def _peek(self) :
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    # Move to the next token and return the current one
    def _advance(self) :
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    # Verify current token has expected type and return it
    def _expect_type(self, ttype: str) :
        tok = self._peek()
        if not tok or tok.type != ttype:
            got = tok.value if tok else "end-of-line"
            raise SyntaxError_(f"Expected {ttype} but got '{got}'")
        return self._advance()

    # Verify current token has expected value and return it
    def _expect_value(self, value: str) :
        tok = self._peek()
        if not tok or tok.value != value:
            got = tok.value if tok else "end-of-line"
            raise SyntaxError_(f"Expected '{value}' but got '{got}'")
        return self._advance()

    # Check if we reached the end of tokens
    def _at_end(self) :
        return self.pos >= len(self.tokens)

    # Parse and classify a statement (declaration or assignment)
    def parse_statement(self) :
        tok = self._peek()
        if not tok: raise SyntaxError_("Empty statement")
        if tok.type == "KEYWORD" and tok.value in TYPE_KEYWORDS: return self._parse_declaration()
        if tok.type == "IDENTIFIER": return self._parse_assignment()
        raise SyntaxError_(f"Unexpected start of statement: '{tok.value}'")

    # Parse a variable declaration statement
    def _parse_declaration(self) :
        type_tok = self._advance()
        vars_dec = []
        while True:
            id_tok = self._expect_type("IDENTIFIER")
            vars_dec.append(id_tok.value)
            nxt = self._peek()
            if nxt and nxt.value == "=":
                self._advance()
                self._parse_expression()
                nxt = self._peek()
            if nxt and nxt.value == ",":
                self._advance(); continue
            elif nxt and nxt.value == ";":
                self._advance(); break
            else:
                got = nxt.value if nxt else "end-of-line"
                raise SyntaxError_(f"Expected ',' or ';' but got '{got}'")
        return f"Declaration (type={type_tok.value}, vars=[{', '.join(vars_dec)}])"

    # Parse a variable assignment statement
    def _parse_assignment(self) :
        id_tok = self._advance()
        self._expect_value("=")
        self._parse_expression()
        self._expect_value(";")
        return f"Assignment (var={id_tok.value})"

    # Parse an expression with addition and subtraction operators
    def _parse_expression(self):
        self._parse_term()
        while (p := self._peek()) and p.type == "OPERATOR" and p.value in ("+", "-"):
            self._advance()
            self._parse_term()

    # Parse a term with multiplication and division operators
    def _parse_term(self):
        self._parse_factor()
        while (p := self._peek()) and p.type == "OPERATOR" and p.value in ("*", "/"):
            self._advance()
            self._parse_factor()

    # Parse a factor (number, variable, or parenthesized expression)
    def _parse_factor(self):
        tok = self._peek()
        if not tok: raise SyntaxError_("Unexpected end-of-line in expression")
        if tok.type in ("NUMBER", "FLOAT", "STRING", "IDENTIFIER"):
            self._advance(); return
        if tok.value == "(":
            self._advance()
            self._parse_expression()
            self._expect_value(")")
            return
        raise SyntaxError_(f"Unexpected token '{tok.value}'")

# ─────────────────────────────────────────────
#  FLASK ROUTES (With HTML)
# ─────────────────────────────────────────────
# Serve the home page with the compiler interface
@app.route('/')
def home():
    return render_template('index.html')

# Process code compilation: tokenize with lexer and parse with syntax analyzer
@app.route('/compile', methods=['POST'])
def compile_code():
    code = request.json.get('code', '')
    
    # Run Lexer
    lexer = LexicalAnalyzer()
    all_lines = lexer.tokenize(code)
    
    # Keep raw lines for better error message
    raw_lines = [line.strip() for line in code.splitlines() if line.strip()]
    
    tokens_out = []
    for line in all_lines:
        for tok in line:
            tokens_out.append({"value": tok.value, "type": tok.type})
            
    # Run Parser
    syntax_out = []
    # Each line's tokens are parsed separately, and we also send the raw line for better error messages
    for line_tokens, raw_line in zip(all_lines, raw_lines):
        if not line_tokens: continue
        parser = Parser(line_tokens)
        try:
            msg = parser.parse_statement()
            syntax_out.append({"ok": True, "type": "Valid Statement", "msg": msg, "line": raw_line})
        except SyntaxError_ as e:
            syntax_out.append({"ok": False, "type": "Syntax Error", "msg": str(e), "line": raw_line})

    return jsonify({
        "tokens": tokens_out,
        "syntax": syntax_out
    })

if __name__ == '__main__':
    app.run(debug=True)