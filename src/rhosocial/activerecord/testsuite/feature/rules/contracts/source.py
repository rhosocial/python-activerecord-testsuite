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
RULE_IDS = ("SRC-06", "SRC-07")



import ast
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


def source_paths(subject: ExpressionSubject) -> Iterator[Path]:
    """Every Python file under every root -- the whole namespace, nothing skipped."""
    for root in subject.roots:
        yield from source_files(root.path)


def _parse(path: Path) -> ast.AST:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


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


def dynamic_offenders(subject: ExpressionSubject) -> List[str]:
    """Every reference to the dynamic family, wherever it is written."""
    found: List[str] = []
    for path in source_paths(subject):
        try:
            tree = _parse(path)
        except (OSError, SyntaxError, ValueError):
            # The parse rule reports this file; reading it twice adds nothing.
            continue
        for node in ast.walk(tree):
            name = _dynamic_name(node)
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
