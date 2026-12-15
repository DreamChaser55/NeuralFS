import re
from dataclasses import dataclass
from typing import Callable, Iterator, List, Optional


ARGUMENT_CONDITIONALS = frozenset({"when-argument", "every-time-argument"})
_LITERAL_PROVIDER_START = {
    "any-of": 0,
    "every-of": 0,
    "random-of": 0,
    "random-multiple-of": 0,
    "in-sequence": 0,
    "number-of": 1,
    "first-of": 1,
}


class SexpNode:
    """
    Represents a node in the Symbolic Expression (SEXP) tree.
    Mirrors the 'sexp_node' structure from FreeSpace Open's C++ engine.
    """
    def __init__(self, text: str = "", is_list: bool = False, is_quoted: bool = False):
        """
        Initialize a SEXP node.
        :param text: The raw string content of the node (e.g., operator name or atom value).
        :param is_list: True if this node is a container for a list of children (an operator call).
        :param is_quoted: True if the atom came from a double-quoted string.
        """
        self.text = text          # The raw string (e.g., "when", "Alpha 1", "100")
        self.is_list = is_list    # True if this node wraps a list of children
        self.is_quoted = is_quoted
        self.start = self.end = None  # Half-open source offsets for lossless authoring expansion.
        self.children: List['SexpNode'] = [] # List of child nodes
        self.parent: Optional['SexpNode'] = None # Reference to parent for traversal

    def add_child(self, node: 'SexpNode'):
        """
        Adds a child node to this container node.
        :param node: The child SexpNode to add.
        """
        node.parent = self
        self.children.append(node)

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()

    def __repr__(self) -> str:
        if self.is_list:
            children_str = " ".join([str(c) for c in self.children])
            return f"({self.text} {children_str})" if children_str else f"({self.text})"
        return f'"{self.text}"' if self.is_quoted else self.text


class SexpParser:
    """
    Parser for Symbolic Expression (SEXP) strings.
    Implements a recursive descent parser to convert LISP-like strings into SexpNode trees.
    """
    def __init__(self):
        """Initialize the parser state."""
        self.tokens: List[str] = []
        self.cursor = 0

    def parse(self, text: str) -> List[SexpNode]:
        """
        Main entry point for parsing one or more top-level SEXP expressions from a string.

        Parser state (token list and cursor) is reset on each call, so the same
        ``SexpParser`` instance can be reused across multiple FSIF fields.  The
        returned list may contain more than one root node: some FSIF fields such
        as ``initial_orders`` allow multiple consecutive operator expressions
        (e.g. several ``ai-*`` goals separated by newlines), each of which
        becomes its own root node.

        :param text: The raw SEXP string (e.g., ``'(when (true) (do-nothing))'``).
        :return: A list of root ``SexpNode`` objects representing the parsed
            expression tree(s).  Returns an empty list when *text* contains only
            whitespace or comments.
        :raises SyntaxError: If a parenthesis or quoted string is unterminated,
            or if the input contains an unexpected closing parenthesis.
        """
        self.tokens = self._tokenize(text)
        self.cursor = 0
        roots = []
        while self.cursor < len(self.tokens):
            node = self._parse_node()
            if node:
                roots.append(node)
        return roots

    def parse_field(self, text: str, multiple: bool = False) -> List[SexpNode]:
        """Read complete operator expressions. Only initial orders allow several roots."""
        roots = self.parse(text)
        if not roots or (not multiple and len(roots) != 1):
            requirement = "one or more expressions" if multiple else "exactly one expression"
            raise SyntaxError(f"Expected {requirement}, found {len(roots)}")
        if any(not node.is_list or not node.text or node.text == "<container>" for node in roots):
            raise SyntaxError("Expected a parenthesized operator expression")
        return roots

    def _tokenize(self, text):
        # Keep quotes until the tree is built, so even a quoted "(" is a literal.
        tokens = []
        self.spans = []
        i = 0
        while i < len(text):
            char = text[i]
            if char.isspace():
                i += 1
            elif char == ";":
                newline = text.find("\n", i)
                i = len(text) if newline == -1 else newline + 1
            elif char in "()":
                self.spans.append((i, i+1))
                tokens.append(char)
                i += 1
            elif char == '"':
                end = text.find('"', i + 1)
                if end == -1:
                    raise SyntaxError("Unterminated quoted string")
                self.spans.append((i, end+1))
                tokens.append(text[i:end + 1])
                i = end + 1
            else:
                start = i
                while i < len(text) and not text[i].isspace() and text[i] not in '();"':
                    i += 1
                self.spans.append((start, i))
                tokens.append(text[start:i])
        return tokens

    def _parse_node(self):
        start = self.spans[self.cursor][0]
        node = self._read_node()
        node.start, node.end = start, self.spans[self.cursor-1][1]
        return node

    def _read_node(self):
        token = self.tokens[self.cursor]
        self.cursor += 1
        if token == ")":
            raise SyntaxError("Unexpected closing parenthesis")
        if token != "(":
            quoted = token.startswith('"')
            return SexpNode(text=token[1:-1] if quoted else token, is_quoted=quoted)

        if self.cursor == len(self.tokens):
            raise SyntaxError("Missing closing parenthesis")
        operator = self.tokens[self.cursor]
        if operator == ")":
            self.cursor += 1
            return SexpNode(is_list=True)
        if operator == "(":
            node = SexpNode(text="<container>", is_list=True)
        else:
            self.cursor += 1
            node = SexpNode(text=operator, is_list=True)
        while self.cursor < len(self.tokens):
            if self.tokens[self.cursor] == ")":
                self.cursor += 1
                return node
            node.add_child(self._parse_node())
        raise SyntaxError("Missing closing parenthesis")


def argument_provider_for(node: SexpNode) -> Optional[SexpNode]:
    """Find the provider visible in an argument conditional's condition or actions."""
    while node.parent is not None:
        parent = node.parent
        if parent.text.casefold() in ARGUMENT_CONDITIONALS and parent.children[0] is not node:
            return parent.children[0]
        node = parent
    return None


def argument_values(
    node: SexpNode, *, is_declared_name: Optional[Callable[[str], bool]] = None,
) -> Iterator[Optional[str]]:
    """Yield literal candidates or None for unresolved values. Declared names can resemble references."""
    text = node.text
    if node.is_list:
        yield None
    elif text == "<argument>":
        provider = argument_provider_for(node)
        start = _LITERAL_PROVIDER_START.get(provider.text.casefold()) if provider is not None else None
        if provider is None or start is None or len(provider.children) <= start:
            yield None
        else:
            for candidate in provider.children[start:]:
                yield from argument_values(candidate, is_declared_name=is_declared_name)
    elif text.startswith(("@", "&&")) or (text.startswith("&") and text.endswith("&")):
        yield text if is_declared_name and is_declared_name(text) else None
    else:
        yield text


def integer_literal(node: SexpNode) -> Optional[int]:
    """Read an unquoted FSO integer without guessing dynamic values or overflow."""
    if node.is_list or node.is_quoted or not re.fullmatch(r"[+-]?[0-9]{1,31}", node.text):
        return None
    value = int(node.text)
    return value if -(2**31) <= value < 2**31 else None


def boolean_literal(node: SexpNode) -> Optional[bool]:
    """Return a known Boolean constant, or None for a runtime expression."""
    if node.is_quoted or node.children:
        return None
    if node.text in ("true", "false"):
        return node.text == "true"
    value = integer_literal(node)
    return None if value is None else bool(value)


@dataclass(frozen=True)
class ParsedSexp:
    roots: tuple[SexpNode, ...] = ()
    tokens: tuple[str, ...] = ()
    error: Optional[str] = None


class SexpCache:
    """Reuse parsed fields for the duration of a mission validation run."""

    def __init__(self) -> None:
        self._fields: dict[tuple[str, bool], ParsedSexp] = {}

    def parse(self, text: str, *, multiple: bool = False) -> ParsedSexp:
        key = (text, multiple)
        if key not in self._fields:
            parser = SexpParser()
            try:
                roots = parser.parse_field(text, multiple=multiple)
            except RecursionError:
                result = ParsedSexp(error="Expression nesting exceeds the parser limit")
            except SyntaxError as exc:
                result = ParsedSexp(error=str(exc))
            else:
                result = ParsedSexp(tuple(roots), tuple(parser.tokens))
            self._fields[key] = result
        return self._fields[key]
