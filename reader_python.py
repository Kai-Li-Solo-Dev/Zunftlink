import ast
import re

from model import norm_hash, disambiguate_fqns, make_part

PY_NUM_PATTERN = r"\b\d+(?:\.\d+)?\b"
PY_CONST_PREFIXES = ("FACTORY_", "VALID_", "DEFAULT_")
PY_MAX_LITERALS = 12


def py_is_dunder(name):
    return name.startswith("__") and name.endswith("__")


def py_is_const_name(name):
    return name.isupper() or name.startswith(PY_CONST_PREFIXES)


def py_assign_name(node):
    if isinstance(node, str):
        try:
            node = next(iter(ast.parse(node).body), None)
        except SyntaxError:
            return None
    if isinstance(node, ast.AnnAssign):
        targets = [node.target]
    elif isinstance(node, ast.Assign):
        targets = node.targets
    else:
        return None
    if list(map(type, targets)) == [ast.Name]:
        return targets[0].id
    return None


def py_dict_keys(value):
    if isinstance(value, str):
        try:
            value = ast.parse(value, mode="eval").body
        except SyntaxError:
            return []
    if not isinstance(value, ast.Dict):
        return []
    strs = [k.value for k in value.keys if type(getattr(k, "value", None)) is str]
    return sorted(set(filter(str.isidentifier, strs)))


def py_snippet(lines, start, end):
    return "\n".join(lines[start - 1:end])


def py_literals(snippet):
    nums = re.findall(PY_NUM_PATTERN, snippet)
    return sorted(set(nums))[:PY_MAX_LITERALS]


def py_make_item(kind, base_fqn, defs, context_path, node):
    if isinstance(node, str):
        node = ast.parse(node).body[0]
    return {"kind": kind, "base_fqn": base_fqn, "defs": defs, "context_path": context_path, "start": node.lineno, "end": node.end_lineno}


def py_member_item(uri, cls, child):
    if isinstance(child, str):
        try:
            child = next(iter(ast.parse(child).body), None)
        except SyntaxError:
            return None
    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
        if py_is_dunder(child.name):
            return None
        m = child.name
        return py_make_item("method", f"{uri}::{cls}.{m}", sorted({f"{cls}.{m}", m}), [uri, cls, m], child)
    a = py_assign_name(child)
    if a is None:
        return None
    return py_make_item("attribute", f"{uri}::{cls}.{a}", sorted({f"{cls}.{a}", a}), [uri, cls, a], child)


def py_class_items(uri, node):
    if isinstance(node, str):
        try:
            node = next(iter(ast.parse(node).body), None)
        except SyntaxError:
            return []
    if not isinstance(node, ast.ClassDef):
        return []
    cls = node.name
    items = [py_make_item("class", f"{uri}::{cls}", [cls], [uri, cls], node)]
    for child in node.body:
        it = py_member_item(uri, cls, child)
        if it is not None:
            items.append(it)
    return items


def py_top_item(uri, node):
    if isinstance(node, str):
        try:
            node = next(iter(ast.parse(node).body), None)
        except SyntaxError:
            return None
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return py_make_item("function", f"{uri}::{node.name}", [node.name], [uri, node.name], node)
    if not isinstance(node, ast.Assign):
        return None
    name = py_assign_name(node)
    if not py_is_const_name(str(name)):
        return None
    defs = sorted(set([name] + py_dict_keys(node.value)))
    return py_make_item("constant", f"{uri}::{name}", defs, [uri, name], node)


def py_collect_items(uri, tree):
    if isinstance(tree, str):
        try:
            tree = ast.parse(tree)
        except SyntaxError:
            return []
    items = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            items.extend(py_class_items(uri, node))
        else:
            it = py_top_item(uri, node)
            if it is not None:
                items.append(it)
    return items


def py_build_part(uri, fqn, item, lines):
    s = item["start"]
    e = item["end"]
    snippet = py_snippet(lines, s, e)
    literals = py_literals(snippet)
    content_hash = norm_hash(snippet)
    return make_part(side="code", uri=uri, fqn=fqn, kind=item["kind"], start_line=s, end_line=s, enclosing_start=s, enclosing_end=e, context_path=item["context_path"], anchors={"defs": item["defs"], "literals": literals}, content_hash=content_hash, section_role="active", file_role="active_code")


def parse_python(uri, text):
    if not isinstance(uri, str) or uri == "":
        raise ValueError("uri must be a non-empty str")
    if not isinstance(text, str):
        raise ValueError("text must be a str")
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {"parts": [], "duplicates": {}}
    items = py_collect_items(uri, tree)
    lines = re.split(r"\r\n|\r|\n", text)
    res = disambiguate_fqns(list(map(lambda it: {"base_fqn": it["base_fqn"].replace("#", "")}, items)))
    parts = list(map(lambda pair: py_build_part(uri, pair[0], pair[1], lines), zip(res["fqns"], items)))
    return {"parts": parts, "duplicates": res["duplicates"]}
