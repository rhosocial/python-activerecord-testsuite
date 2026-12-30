# src/rhosocial/activerecord/testsuite/feature/rules/contracts/source.py
"""Every source file is readable, and every construct in it is addressable.

Two claims, both read from the AST of every Python file under the subject's
roots -- no directory is a demonstration, a document or an exception:

* **it parses.** A file the interpreter cannot read asserts nothing and hides
  every rule that would have looked at it. Reporting the parse failure as the
  finding is the only way it cannot pass silently.
* **it is addressable.** ``getattr``/``setattr`` and their family
  (``hasattr``/``delattr``), ``eval``/``exec`` and ``__import__`` take an
  identity that is computed at run time rather than written down. The formal
  description fixes a backend's surface as declared members and declared
  inputs: a name resolved from a string is not declared, so no proof can
  attribute behaviour to it. The ban is on the *use*, not only on the call --
  aliasing one and calling it later is the same construct.

A backend is not one layer: driver, connection, introspection and CLI code are
all part of it, and the claim is about the whole namespace. What a file does
with the name is not considered, because the AST cannot know.
"""

#: Rules this module asserts. See ``rule_ids.py`` for what each claims,
#: which language facts it depends on, and where it is enforced.
from __future__ import annotations
RULE_IDS = ("SRC-06", "SRC-07", "SRC-09", "SRC-11", "SRC-12")



import ast
import io
import re
import tokenize
from pathlib import Path
from typing import Iterator, List

from .naming import source_files
from .subject import ExpressionSubject

#: One family: every name that turns a spelling into an identity or a program
#: text into code. ``import_module`` is not here -- it names a module, and the
#: import rule already reads its literal argument.
_DYNAMIC_NAMES = frozenset(
    {"getattr", "setattr", "hasattr", "delattr", "eval", "exec", "__import__"}
)

#: Verbs the backend may not use for producing SQL. ``format`` is the one
#: spelling the dialect side looks up; a second verb forks the vocabulary and
#: makes an override unable to find its target by name. ``rebuild`` is a
#: different word and is not matched, because a word boundary sits before
#: ``build`` inside it.
FORBIDDEN_VERBS = frozenset(
    {
        "render",
        "renderer",
        "renderers",
        "rendered",
        "rendering",
        "build",
        "builder",
        "builders",
        "building",
        "builds",
    }
)

#: Test-helper names that wrap an expression in a second constructor. The
#: expression classes are the constructors; a helper with one of these names
#: hides which node a test actually builds and drifts from the expression it
#: was meant to exercise.
EXPRESSION_FACTORY_NAMES = frozenset(
    {
        "_action",
        "_merge",
        "_update",
        "_insert",
        "_make_expression",
        "_make_statement",
        "_make_action",
        "_make_merge",
        "_build_expression",
        "_render_expression",
    }
)

#: The leading word of an identifier: leading underscores, one capitalized or
#: lower-case word, then the rest. A domain term such as ``PartitionBuildRequest``
#: leads with ``Partition`` and is not a SQL-producing verb; an engine name such
#: as ``JSON_BUILD_OBJECT`` leads with ``JSON``. Only an identifier that *starts*
#: with the forbidden verb claims it as the behaviour it names.
_LEADING_WORD = re.compile(r"^_*([A-Za-z][a-z]*)")

#: The same verbs in prose (comments and docstrings). A comment describes the
#: behaviour; a second verb there teaches the reader the vocabulary the rule
#: removes. ``rebuild`` is a different word, and an engine name with underscores
#: is one token, so neither matches.
FORBIDDEN_PROSE = re.compile(
    r"\b(render|renderer|renderers|rendered|rendering|renders|"
    r"build|builder|builders|building|builds|built(?!-in\b))\b",
    re.IGNORECASE,
)


def source_paths(subject: ExpressionSubject) -> Iterator[Path]:
    """Every Python file under every root -- the whole namespace, nothing skipped."""
    for root in subject.roots:
        yield from source_files(root.path)


def _parse(path: Path) -> ast.AST:
    return ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))


def parse_offenders(subject: ExpressionSubject) -> List[str]:
    """Files the interpreter cannot read, with the reason."""
    found: List[str] = []
    for path in source_paths(subject):
        try:
            _parse(path)
        except (OSError, SyntaxError, ValueError) as error:
            found.append(f"{path.as_posix()}: {error.__class__.__name__}: {error}")
    return found


def _dynamic_name(node: ast.AST) -> str:
    """The forbidden name an expression reads, if any."""
    if isinstance(node, ast.Name):
        return node.id if node.id in _DYNAMIC_NAMES else ""
    if isinstance(node, ast.Attribute):
        return node.attr if node.attr in _DYNAMIC_NAMES else ""
    return ""


def _identifier_names(node: ast.AST) -> Iterator[str]:
    """The declared names a definition contributes to the vocabulary.

    Only declaration sites are read: a function, method or class name, a
    parameter, and an assigned name. A reference such as ``builder.build`` is a
    use of a name declared elsewhere; renaming the declaration changes it, and
    reading the use would report the same defect twice.
    """
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        yield node.name
    elif isinstance(node, ast.arg):
        yield node.arg
    elif isinstance(node, (ast.Assign, ast.AnnAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for target in targets:
            if isinstance(target, ast.Name):
                yield target.id


def _forbidden_verb(name: str) -> str:
    """The forbidden verb an identifier leads with, or an empty string."""
    match = _LEADING_WORD.match(name)
    if match is None:
        return ""
    word = match.group(1).lower()
    return word if word in FORBIDDEN_VERBS else ""


def dynamic_offenders(subject: ExpressionSubject) -> List[str]:
    """Every reference to the dynamic family, wherever it is written."""
    found: List[str] = []
    for path in source_paths(subject):
        try:
            tree = _parse(path)
        except (OSError, SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            name = _dynamic_name(node)
            if name:
                found.append(f"{path.as_posix()}:{node.lineno}: {name}")
    return found


def vocabulary_offenders(subject: ExpressionSubject) -> List[str]:
    """Names that use a second verb for producing SQL."""
    found: List[str] = []
    for path in source_paths(subject):
        try:
            tree = _parse(path)
        except (OSError, SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            name = next(
                (
                    candidate
                    for candidate in _identifier_names(node)
                    if _forbidden_verb(candidate)
                ),
                "",
            )
            if name:
                found.append(f"{path.as_posix()}:{node.lineno}: {name}")
    return found


def test_every_source_file_parses(subject: ExpressionSubject) -> None:
    """A file that does not parse is a finding, never a silent skip."""
    offenders = parse_offenders(subject)
    assert not offenders, "source files that do not parse:\n" + "\n".join(offenders)


def test_no_dynamic_constructs(subject: ExpressionSubject) -> None:
    """Identity is declared, never computed from a string."""
    offenders = dynamic_offenders(subject)
    assert not offenders, (
        "dynamic constructs in the backend namespace:\n" + "\n".join(offenders)
    )


def test_backend_vocabulary_uses_format_only(subject: ExpressionSubject) -> None:
    """SQL-producing behaviour is named ``format`` and nothing else."""
    offenders = vocabulary_offenders(subject)
    assert not offenders, (
        f"names that use a second verb for producing SQL in {subject.label}:\n"
        + "\n".join(offenders)
    )


def _test_root(subject: ExpressionSubject) -> Path:
    """The project's test tree, from the first root's layout."""
    return subject.roots[0].path.parents[5] / "tests"


def expression_factory_offenders(subject: ExpressionSubject) -> List[str]:
    """Test helpers that wrap an expression in a second constructor."""
    root = _test_root(subject)
    if not root.is_dir():
        return []
    found: List[str] = []
    for path in root.rglob("*.py"):
        try:
            tree = _parse(path)
        except (OSError, SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name in EXPRESSION_FACTORY_NAMES:
                    found.append(f"{path.as_posix()}:{node.lineno}: {node.name}")
    return found


def test_expressions_are_instantiated_directly(subject: ExpressionSubject) -> None:
    """A test names the expression class at the use site, not through a factory."""
    offenders = expression_factory_offenders(subject)
    assert not offenders, (
        f"expression factories in {subject.label}'s tests:\n" + "\n".join(offenders)
    )


def _docstring_lines(tree: ast.AST) -> Iterator[int]:
    """Line numbers covered by a module, class or function docstring."""
    for node in ast.walk(tree):
        if not isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            continue
        body = getattr(node, "body", ())
        if not body:
            continue
        first = body[0]
        if not isinstance(first, ast.Expr):
            continue
        value = first.value
        if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
            continue
        end = getattr(value, "end_lineno", value.lineno) or value.lineno
        yield from range(value.lineno, end + 1)


def prose_offenders(subject: ExpressionSubject) -> List[str]:
    """Comments and docstrings that use a second verb for producing SQL."""
    found: List[str] = []
    for path in source_paths(subject):
        try:
            text = path.read_text(encoding="utf-8-sig")
            tree = ast.parse(text, filename=str(path))
        except (OSError, SyntaxError, ValueError):
            continue
        lines = text.splitlines()
        prose_lines = set(_docstring_lines(tree))
        try:
            tokens = tokenize.generate_tokens(io.StringIO(text).readline)
            for token in tokens:
                if token.type == tokenize.COMMENT:
                    prose_lines.add(token.start[0])
        except (tokenize.TokenError, IndentationError):
            pass
        for line_number in sorted(prose_lines):
            if 1 <= line_number <= len(lines):
                for match in FORBIDDEN_PROSE.finditer(lines[line_number - 1]):
                    found.append(
                        f"{path.as_posix()}:{line_number}: {match.group(0)}"
                    )
    return found


def test_prose_uses_format_only(subject: ExpressionSubject) -> None:
    """Comments and docstrings name the SQL-producing behaviour format."""
    offenders = prose_offenders(subject)
    assert not offenders, (
        f"comments and docstrings that use a second verb in {subject.label}:\n"
        + "\n".join(offenders)
    )

