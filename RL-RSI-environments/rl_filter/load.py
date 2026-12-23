"""Read-only task loading. Only the files in READ are opened; *.enc payloads never are."""
import ast, json


def lineno(text, needle):
    """1-based line of needle; 0 when it (or the file) is absent."""
    i = text.find(needle) if needle else -1
    return text.count("\n", 0, i) + 1 if i >= 0 else 0


def as_list(v):
    """Benchmarks store test lists as a list, a JSON string or a Python-literal string."""
    if v is None or isinstance(v, list):
        return v or []
    if not v.strip():
        return []
    for parse in (json.loads, ast.literal_eval):
        try:
            x = parse(v)
            return x if isinstance(x, list) else [x]
        except (ValueError, SyntaxError):
            pass
    return [v.strip()]
