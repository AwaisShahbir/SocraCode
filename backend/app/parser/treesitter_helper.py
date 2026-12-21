from functools import lru_cache
from typing import Optional, Tuple


@lru_cache(maxsize=4)
def _get_parser(language: str):
    """Lazily construct and cache a tree-sitter Parser for 'java' or 'cpp'."""
    try:
        from tree_sitter import Language, Parser  # type: ignore

        if language == "java":
            import tree_sitter_java  # type: ignore

            return Parser(Language(tree_sitter_java.language()))
        if language == "cpp":
            import tree_sitter_cpp  # type: ignore

            return Parser(Language(tree_sitter_cpp.language()))
    except Exception:
        return None
    return None


def find_syntax_error(language: str, code: str) -> Optional[Tuple[int, int, str]]:
    """
    Parse Java or C++ code with tree-sitter and return the first syntax error
    as (1-based line_number, 1-based column_number, descriptive_message), or None.
    """
    if not code or not code.strip():
        return None

    parser = _get_parser(language.lower().strip())
    if parser is None:
        return None

    try:
        tree = parser.parse(code.encode("utf-8", errors="replace"))
    except Exception:
        return None

    root = tree.root_node
    if not root.has_error:
        return None

    stack = [root]
    while stack:
        node = stack.pop()
        if node.is_missing:
            line = node.start_point[0] + 1
            col = node.start_point[1] + 1
            token_name = node.type or "token"
            return line, col, f"Syntax error: missing '{token_name}' near line {line}."
        if node.type == "ERROR":
            line = node.start_point[0] + 1
            col = node.start_point[1] + 1
            return line, col, f"Syntax error detected near line {line}, column {col}."
        # Push children in reverse order so leftmost error is visited first
        for child in reversed(node.children):
            if child.has_error or child.is_missing:
                stack.append(child)

    return None
