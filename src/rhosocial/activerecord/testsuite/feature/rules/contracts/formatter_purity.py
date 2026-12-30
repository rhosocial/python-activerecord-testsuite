# src/rhosocial/activerecord/testsuite/feature/rules/contracts/formatter_purity.py
"""A formatter decides on values, never on the shape of a spelling.

A formatter turns an expression into text. What it renders is decided by the
value it was given -- a declared kind, a class, a member of a table -- and never
by inspecting the characters of a name: a prefix, a suffix, a split on a
separator, a substring test. A spelling is not an identity. When a spelling
decides a branch, renaming something silently changes rendering, and a name that
merely looks like another takes the branch meant for it; the rename has no
owner to fail at, so the defect is found by a caller months later. The value
object is the thing that decides, and the formatter asks it.

Banned inside every ``format_*`` / ``_format_*`` method:

* the string-shape calls ``startswith``, ``endswith``, ``split``, ``rsplit``,
  ``splitlines``, ``partition``, ``rpartition``, ``find``, ``rfind``,
  ``removeprefix``, ``removesuffix``, and ``count`` / ``index`` / ``rindex``
  read on a receiver this module can tell is a string;
* the substring tests ``x in "literal"`` and ``x not in "literal"`` -- a
  membership test whose other side is a string literal, including the generator
  shape ``any(token in "()" for token in ...)``.

Allowed, and not confused with the ban:

* equality -- ``x == "VARCHAR"`` / ``x != "INTEGER"`` compares a whole value;
* membership in a set, list, tuple or dict of exact values -- ``x in {...}``;
* case normalisation -- ``upper``, ``lower``, ``casefold`` -- which changes the
  spelling's case so a comparison can be made, not which branch is taken;
* the tidy-up calls ``strip``, ``lstrip``, ``rstrip``, ``replace``, which
  normalise the text a formatter emits and decide nothing.

The scan walks the AST of every Python file under each subject root, and reads
only functions whose name is a formatter name -- nested helpers included, since a
helper that decides by spelling is the same defect one call deeper. Nothing is
imported: a shipped example may open a connection at import time.

What this cannot see, and deliberately does not guess:

* ``.count()`` / ``.index()`` / ``.rindex()`` on a receiver whose type is not
  statically evident are **not** reported. The evidence accepted is a string
  literal receiver, a name the formatter itself binds to a string (``str(...)``,
  a string literal, or a ``str`` annotation) or annotates ``str``, and the
  result of a call that only a string answers (``strip``/``replace``/the banned
  family). A collection is the more common receiver in real code, so the check
  prefers a missed site to a false alarm;
* a decision made in a non-formatter helper and merely *called* by a formatter;
* a shape test performed on a value the formatter received through a name the
  scan cannot type, and any comparison assembled through ``eval``.
"""

#: Rules this module asserts. See ``rule_ids.py`` for what each claims,
#: which language facts it depends on, and where it is enforced.
from __future__ import annotations

RULE_IDS = ("SRC-08",)

import ast
from pathlib import Path
from typing import Iterator, List, Optional, Set

from .naming import source_files
from .subject import ExpressionSubject

#: Both spellings a reader and the dialect side use for a renderer.
FORMATTER_PREFIXES = ("format_", "_format_")

#: String-shape calls that are unambiguously string operations: no collection
#: has them, so a receiver's type needs no evidence to report the call.
_STRING_ONLY_CALLS = frozenset(
    {
        "startswith",
        "endswith",
        "split",
        "rsplit",
        "splitlines",
        "partition",
        "rpartition",
        "find",
        "rfind",
        "removeprefix",
        "removesuffix",
    }
)

#: Calls that a string and a collection both answer. Reported only when the
#: receiver is statically string-shaped, because a collection's ``count`` is a
#: legitimate value question.
_AMBIGUOUS_CALLS = frozenset({"count", "index", "rindex"})

#: Calls whose result, applied to a string, is another string. A receiver that
#: is the result of one of these is string-shaped often enough to report.
_TIDY_CALLS = frozenset({"strip", "lstrip", "rstrip", "replace"})
_STRING_RESULT_CALLS = _TIDY_CALLS | _STRING_ONLY_CALLS

#: How a containment operator is written in a finding.
_SPELLING = {ast.In: "in", ast.NotIn: "not in"}


def _is_formatter_name(name: str) -> bool:
    """Whether a function name is one the dialect side looks up."""
    return name.startswith(FORMATTER_PREFIXES)


def _is_string_constant(node: ast.AST) -> bool:
    """Whether an expression is a string literal."""
    return isinstance(node, ast.Constant) and isinstance(node.value, str)


def _str_call(node: ast.AST) -> bool:
    """Whether an expression is a ``str(...)`` conversion."""
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "str"


def _annotation_is_str(node: Optional[ast.AST]) -> bool:
    """Whether an annotation is the builtin ``str``."""
    return isinstance(node, ast.Name) and node.id == "str"


def _string_typed_names(function: ast.AST) -> Set[str]:
    """Names one formatter's own body proves to hold strings.

    Every declaration written inside the formatter counts: assignment from
    ``str(...)``, assignment from a string literal, a ``str`` annotation on an
    assignment, and a ``str`` annotation on a parameter. Evidence is collected
    per formatter, not per file, so a name that is a string in one method and a
    collection in another cannot turn the second into a finding.
    """
    names: Set[str] = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Assign):
            if _str_call(node.value) or _is_string_constant(node.value):
                names.update(target.id for target in node.targets if isinstance(target, ast.Name))
        elif isinstance(node, ast.AnnAssign):
            if _annotation_is_str(node.annotation) and isinstance(node.target, ast.Name):
                names.add(node.target.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            arguments = node.args
            for argument in list(arguments.args) + list(arguments.kwonlyargs):
                if _annotation_is_str(argument.annotation):
                    names.add(argument.arg)
    return names


def _string_shaped(node: ast.AST, names: Set[str]) -> bool:
    """Whether an expression is statically evident to be a string.

    Evidence, in order: a string literal, a name the file proves to be a string,
    a ``str(...)`` conversion, the result of a string-answering call, and a
    method chained onto one of those results.
    """
    if _is_string_constant(node):
        return True
    if isinstance(node, ast.Name):
        return node.id in names
    if _str_call(node):
        return True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr in _STRING_RESULT_CALLS:
            return _string_shaped(node.func.value, names)
    return False


def _formatter_functions(tree: ast.AST) -> List[ast.AST]:
    """Every function statement whose name is a formatter name."""
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and _is_formatter_name(node.name)
    ]


def _owned_nodes(function: ast.AST) -> Iterator[ast.AST]:
    """Everything inside *function*, except a nested formatter's own body.

    A nested helper is part of the formatter and is read here. A nested formatter
    is reported under its own name, so its body is left out rather than
    attributed twice.
    """
    stack: List[ast.AST] = list(function.body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if _is_formatter_name(node.name):
                continue
        yield node
        stack.extend(ast.iter_child_nodes(node))


def _site(path: Path, line: int, function: str, operation: str) -> str:
    """One finding, in the report's one shape."""
    return f"{path.as_posix()}:{line}: {function}: {operation}"


def _call_site(
    path: Path,
    line: int,
    function: str,
    call: ast.Call,
    names: Set[str],
) -> str:
    """The finding a string-shape call is, or an empty string when it is not one."""
    func = call.func
    if not isinstance(func, ast.Attribute):
        return ""
    attr = func.attr
    if attr in _STRING_ONLY_CALLS:
        return _site(path, line, function, f".{attr}()")
    if attr in _AMBIGUOUS_CALLS and _string_shaped(func.value, names):
        return _site(path, line, function, f".{attr}() on a string")
    return ""


def _comparison_site(
    path: Path,
    line: int,
    function: str,
    compare: ast.Compare,
    names: Set[str],
) -> str:
    """The finding a containment test against a spelling is, or empty."""
    operands = [compare.left, *compare.comparators]
    for index, operator in enumerate(compare.ops):
        if not isinstance(operator, (ast.In, ast.NotIn)):
            continue
        spelling = _SPELLING[type(operator)]
        right = operands[index + 1]
        left = operands[index]
        if _is_string_constant(right):
            return _site(path, line, function, f"{spelling} a string literal")
        if _is_string_constant(left) and _string_shaped(right, names):
            return _site(path, line, function, f"{spelling} a string")
    return ""


def _file_sites(path: Path, tree: ast.AST) -> List[str]:
    """Every shape decision inside a file's formatters."""
    found: List[str] = []
    for function in _formatter_functions(tree):
        names = _string_typed_names(function)
        for node in _owned_nodes(function):
            if isinstance(node, ast.Call):
                site = _call_site(path, node.lineno, function.name, node, names)
                if site:
                    found.append(site)
            elif isinstance(node, ast.Compare):
                site = _comparison_site(path, node.lineno, function.name, node, names)
                if site:
                    found.append(site)
    return found


def _parsed(path: Path) -> ast.AST:
    """The file's tree, or an empty module when the interpreter cannot read it."""
    try:
        return ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    except (OSError, SyntaxError, ValueError):
        # The parse rule reports this file; reading it twice adds nothing.
        return ast.Module(body=[], type_ignores=[])


def shape_offenders(subject: ExpressionSubject) -> List[str]:
    """Every formatter that decides a branch from a spelling's shape.

    Each finding is ``path:lineno: function: operation``, so a reader can open
    the file and see the decision the rule objects to.
    """
    found: List[str] = []
    for root in subject.roots:
        for path in source_files(root.path):
            found.extend(_file_sites(path, _parsed(path)))
    return found


def test_formatters_decide_by_value(subject: ExpressionSubject) -> None:
    """A spelling never decides a formatter's branch; the value object does."""
    offenders = shape_offenders(subject)
    assert not offenders, (
        f"formatters that decide by the shape of a spelling in {subject.label}:\n"
        + "\n".join(offenders)
    )
