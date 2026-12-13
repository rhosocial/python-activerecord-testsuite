# src/rhosocial/activerecord/testsuite/feature/rules/contracts/suggestion.py
"""The shape of a backend suggestion, checked against source.

A suggestion answers a question the ActiveRecord layer cannot answer itself. The
same answer must be readable by every caller, so the *shape* is shared even when
the *content* differs per backend. This module audits that shape statically:

**SUG-01** -- a value state is one of ``valued`` / ``absorbed`` / ``absent``.
A family that invents ``actions`` / ``unavailable`` / ``no-protocol`` has moved
the backend's own vocabulary into the value, and a caller comparing states
across families cannot.

**SUG-02** -- "this backend does not implement the protocol" is a fact about the
backend, not about the value. ``no-protocol`` / ``missing-protocol`` belong to
the resolution layer; a value carrying one has turned a structural skip into an
answer.

**SUG-03** -- ``suggest_*`` implementations live in the fixed suggestion
namespace. A method with the contract's name and an unrelated signature is the
worst of both: it looks like a decision point and cannot be called as one.
Consumer-side facades are exempt and are named by the subject.

**SUG-04** -- the protocol class, its method and its value name one point. A
single-method protocol whose method names a different thing is a different
decision point wearing the class's name; a family protocol whose methods ask
different questions should be split.

**SUG-05** -- suggestions are synchronous. The answer is a value; waiting for
one is execution, which lives one layer up.

**SUG-06** -- a capability is the fixed point. A ``supports_*`` signature that
takes a suggestion or a request has made capability depend on policy, and the
one-way dependency is gone.

**SUG-07** -- a collection states its members and whether it publishes them.
"Not a member" and "this backend publishes no catalogue" are different answers,
and a plain list cannot tell them apart.

**SUG-08** -- a suggestion method returns a suggestion. A bare ``False`` or
``None`` puts the answer's *status* in the payload slot, so a caller cannot tell
a refusal from an absent answer.

The audit is a source read; no scanned module is imported. Offenders are pinned
per rule with a small baseline in each owner's own tree: a new offender fails,
and removing an entry from the tree fails too, so a fix cannot quietly change
the score.
"""

from __future__ import annotations

RULE_IDS = (
    "SUG-01",
    "SUG-02",
    "SUG-03",
    "SUG-04",
    "SUG-05",
    "SUG-06",
    "SUG-07",
    "SUG-08",
)

import ast
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, FrozenSet, Iterable, List, Mapping, Optional, Set, Tuple

from .naming import source_files, decorator_name
from .subject import Root

#: The only value states a suggestion may report.
STATE_VALUES: FrozenSet[str] = frozenset({"valued", "absorbed", "absent"})

#: Words that describe a structural skip. They are answers about the backend,
#: so they may not be used as a value state or a value's contents.
STRUCTURAL_SKIP_WORDS: FrozenSet[str] = frozenset({"no-protocol", "missing-protocol"})

#: Annotations that make a suggestion a collection of members.
COLLECTION_ANNOTATIONS: FrozenSet[str] = frozenset({"Dict", "FrozenSet", "List", "Set"})


@dataclass(frozen=True)
class SuggestionSubject:
    """One owner's suggestion namespace, as the audit sees it.

    ``roots`` are the trees whose ``suggestion/`` directories and protocols the
    rule reads. ``resolution_dirs`` names the first-level directories where a
    structural skip is a legitimate answer (core's migration layer); a backend
    has none. ``consumer_facades`` names files that expose ``suggest_*`` on
    purpose without implementing one -- the migration context and the
    type-adaption aggregator -- relative to each root.
    """

    label: str
    roots: Tuple[Root, ...]
    resolution_dirs: Tuple[str, ...] = ()
    consumer_facades: Tuple[str, ...] = ()


Offender = Tuple[str, str]  # (stable key for the baseline, human message)


# ---- source reading ------------------------------------------------------- #


def _files(subject: SuggestionSubject) -> Iterable[Tuple[Root, Path, Path, ast.AST]]:
    for root in subject.roots:
        for path in source_files(root.path):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            except (OSError, SyntaxError, ValueError):
                continue
            yield root, path, path.relative_to(root.path), tree


def _docstring_ids(tree: ast.AST) -> Set[int]:
    """Ids of module/class/function docstrings, so prose is never an offender."""
    found: Set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = getattr(node, "body", ())
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            if isinstance(body[0].value.value, str):
                found.add(id(body[0].value))
    return found


def _in_suggestion(relative: Path) -> bool:
    return "suggestion" in relative.parts


def _in_resolution(subject: SuggestionSubject, relative: Path) -> bool:
    return bool(relative.parts) and relative.parts[0] in subject.resolution_dirs


def _is_consumer_facade(subject: SuggestionSubject, relative: Path) -> bool:
    return relative.as_posix() in subject.consumer_facades


# ---- annotation helpers --------------------------------------------------- #


def _annotation_names(node: Optional[ast.AST]) -> Set[str]:
    """Every simple name and attribute used in an annotation."""
    if node is None:
        return set()
    names: Set[str] = set()
    for item in ast.walk(node):
        if isinstance(item, ast.Name):
            names.add(item.id)
        elif isinstance(item, ast.Attribute):
            names.add(item.attr)
    return names


def _is_collection_annotation(node: Optional[ast.AST]) -> bool:
    if not isinstance(node, ast.Subscript):
        return False
    value = node.value
    name = value.id if isinstance(value, ast.Name) else getattr(value, "attr", "")
    return name in COLLECTION_ANNOTATIONS


def _snake(name: str) -> str:
    """``DMLReturning`` -> ``dml_returning``; ``JSON`` -> ``json``."""
    out: List[str] = []
    for index, character in enumerate(name):
        if character.isupper():
            previous = name[index - 1] if index else ""
            following = name[index + 1] if index + 1 < len(name) else ""
            if out and (not previous.isupper() or following.islower()):
                out.append("_")
            out.append(character.lower())
        else:
            out.append(character)
    return "".join(out)


def _is_dataclass(node: ast.ClassDef) -> bool:
    return any(decorator_name(d) == "dataclass" for d in node.decorator_list)


def _field_annotations(node: ast.ClassDef) -> Dict[str, ast.AST]:
    fields: Dict[str, ast.AST] = {}
    for statement in node.body:
        if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
            fields[statement.target.id] = statement.annotation
    return fields


def _method_names(node: ast.ClassDef) -> Set[str]:
    return {
        item.name for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


# ---- the claims ----------------------------------------------------------- #


def state_vocabulary_offenders(subject: SuggestionSubject) -> List[Offender]:
    """A value state is not one of the canonical three."""
    offenders: List[Offender] = []
    for _, _, relative, tree in _files(subject):
        if not _in_suggestion(relative):
            continue
        docstrings = _docstring_ids(tree)
        for node in ast.walk(tree):
            value: Optional[ast.Constant] = None
            line = 0
            if isinstance(node, ast.Call):
                for keyword in node.keywords:
                    if keyword.arg == "state" and isinstance(keyword.value, ast.Constant):
                        if isinstance(keyword.value.value, str):
                            value, line = keyword.value, node.lineno
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if node.target.id == "state" and isinstance(node.value, ast.Constant):
                    if isinstance(node.value.value, str):
                        value, line = node.value, node.lineno
            if value is None or id(value) in docstrings:
                continue
            if value.value not in STATE_VALUES:
                key = f"{relative.name}::state={value.value}"
                offenders.append(
                    (
                        key,
                        f"{relative.as_posix()}:{line}: state={value.value!r} is not canonical",
                    )
                )
    return offenders


def structural_skip_offenders(subject: SuggestionSubject) -> List[Offender]:
    """A structural skip is spelled inside a value or outside the resolver."""
    offenders: List[Offender] = []
    for _, _, relative, tree in _files(subject):
        if _in_resolution(subject, relative):
            continue
        docstrings = _docstring_ids(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value in STRUCTURAL_SKIP_WORDS and id(node) not in docstrings:
                    key = f"{relative.as_posix()}::{node.value}"
                    offenders.append(
                        (
                            key,
                            f"{relative.as_posix()}:{node.lineno}: {node.value!r} belongs to the resolver, not to a value",
                        )
                    )
    return offenders


def namespace_offenders(subject: SuggestionSubject) -> List[Offender]:
    """A ``suggest_*`` definition outside the fixed namespace."""
    offenders: List[Offender] = []
    for _, _, relative, tree in _files(subject):
        if _in_suggestion(relative) or _is_consumer_facade(subject, relative):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("suggest_"):
                key = f"{relative.as_posix()}::{node.name}"
                offenders.append(
                    (
                        key,
                        f"{relative.as_posix()}:{node.lineno}: {node.name} is declared outside a suggestion package",
                    )
                )
    return offenders


def naming_offenders(subject: SuggestionSubject) -> List[Offender]:
    """The protocol class, method and value do not name one point."""
    offenders: List[Offender] = []
    for _, _, relative, tree in _files(subject):
        if "protocols" not in relative.parts or not _in_suggestion(relative):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef) or not node.name.endswith("SuggestionSupport"):
                continue
            bases = {
                base.id if isinstance(base, ast.Name) else getattr(base, "attr", "")
                for base in node.bases
            }
            if "Protocol" not in bases:
                continue
            point = node.name[: -len("SuggestionSupport")]
            expected = _snake(point)
            methods = [
                item.name
                for item in node.body
                if isinstance(item, ast.FunctionDef) and item.name.startswith("suggest_")
            ]
            for method in methods:
                stem = method[len("suggest_") :]
                allowed = {expected, expected + "s", expected + "es"}
                if len(methods) > 1:
                    # A family protocol may group several questions under one
                    # schema; each method then names its own sub-question.
                    allowed |= {
                        "specific_" + expected,
                        "specific_" + expected + "s",
                        "specific_" + expected + "es",
                    }
                    if stem.startswith(expected + "_"):
                        continue
                elif stem.startswith("specific_" + expected):
                    continue
                if stem not in allowed:
                    key = f"{node.name}::{method}"
                    offenders.append(
                        (
                            key,
                            f"{relative.as_posix()}:{node.lineno}: {node.name}.{method} "
                            f"names a different point (expected suggest_{expected})",
                        )
                    )
    return offenders


def async_offenders(subject: SuggestionSubject) -> List[Offender]:
    """A suggestion method declared ``async``."""
    offenders: List[Offender] = []
    for _, _, relative, tree in _files(subject):
        for node in ast.walk(tree):
            if isinstance(node, ast.AsyncFunctionDef) and node.name.startswith("suggest_"):
                key = f"{relative.as_posix()}::{node.name}"
                offenders.append(
                    (key, f"{relative.as_posix()}:{node.lineno}: async def {node.name}")
                )
    return offenders


def capability_parameter_offenders(subject: SuggestionSubject) -> List[Offender]:
    """A capability whose signature mentions a suggestion or a request."""
    offenders: List[Offender] = []
    for _, _, relative, tree in _files(subject):
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            if not node.name.startswith(("supports_", "is_", "can_")):
                continue
            names = _annotation_names(node.returns)
            for argument in node.args.args:
                names |= _annotation_names(argument.annotation)
            if any(
                name.endswith("Suggestion")
                or name.endswith("SuggestionSupport")
                or name.endswith("Request")
                for name in names
            ):
                key = f"{relative.as_posix()}::{node.name}"
                offenders.append(
                    (
                        key,
                        f"{relative.as_posix()}:{node.lineno}: {node.name} takes or returns a suggestion type",
                    )
                )
    return offenders


def collection_offenders(subject: SuggestionSubject) -> List[Offender]:
    """A collection suggestion without ``published`` and ``verdict``."""
    offenders: List[Offender] = []
    for _, _, relative, tree in _files(subject):
        if not _in_suggestion(relative):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef) or not _is_dataclass(node):
                continue
            if not node.name.endswith("Suggestion"):
                continue
            fields = _field_annotations(node)
            if "alternatives" in fields or "operations" in fields:
                continue
            if not any(_is_collection_annotation(annotation) for annotation in fields.values()):
                continue
            methods = _method_names(node)
            missing = []
            if "published" not in fields:
                missing.append("published")
            if "verdict" not in methods:
                missing.append("verdict")
            if missing:
                key = f"{node.name}::missing-{'+'.join(missing)}"
                offenders.append(
                    (
                        key,
                        f"{relative.as_posix()}:{node.lineno}: {node.name} is a collection "
                        f"without {', '.join(missing)}",
                    )
                )
    return offenders


def bare_return_offenders(subject: SuggestionSubject) -> List[Offender]:
    """A ``suggest_*`` method returning a bare ``False`` or ``None``."""
    offenders: List[Offender] = []
    for _, _, relative, tree in _files(subject):
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef) or not node.name.startswith("suggest_"):
                continue
            for item in ast.walk(node):
                if not isinstance(item, ast.Return) or not isinstance(item.value, ast.Constant):
                    continue
                if item.value.value is False or item.value.value is None:
                    key = f"{relative.as_posix()}::{node.name}->{item.value.value!r}"
                    offenders.append(
                        (
                            key,
                            f"{relative.as_posix()}:{item.lineno}: {node.name} returns {item.value.value!r}",
                        )
                    )
    return offenders


# ---- baseline discipline -------------------------------------------------- #


def _assert_within_baseline(
    rule: str, offenders: List[Offender], baseline: Mapping[str, FrozenSet[str]]
) -> None:
    """Fail on a new offender, and on a baseline entry that no longer applies.

    The second half is what keeps the baseline honest: a fixed violation must be
    removed from the list, so the recorded score cannot drift downwards without
    anyone noticing.
    """
    current: Dict[str, List[str]] = {}
    for key, message in offenders:
        current.setdefault(key, []).append(message)
    known = set(baseline.get(rule, frozenset()))
    new_keys = sorted(set(current) - known)
    stale_keys = sorted(known - set(current))
    problems: List[str] = []
    for key in new_keys:
        problems.append(f"new {rule} violation [{key}]: " + "; ".join(current[key]))
    for key in stale_keys:
        problems.append(f"{rule} baseline entry no longer applies: {key}")
    assert not problems, "\n".join(problems)


# ---- the tests every consumer runs --------------------------------------- #


def test_a_value_state_is_one_of_the_three(
    suggestion_subject: SuggestionSubject,
    suggestion_baseline: Mapping[str, FrozenSet[str]],
) -> None:
    _assert_within_baseline(
        "SUG-01", state_vocabulary_offenders(suggestion_subject), suggestion_baseline
    )


def test_a_structural_skip_is_not_a_value(
    suggestion_subject: SuggestionSubject,
    suggestion_baseline: Mapping[str, FrozenSet[str]],
) -> None:
    _assert_within_baseline(
        "SUG-02", structural_skip_offenders(suggestion_subject), suggestion_baseline
    )


def test_suggestion_methods_live_in_the_fixed_namespace(
    suggestion_subject: SuggestionSubject,
    suggestion_baseline: Mapping[str, FrozenSet[str]],
) -> None:
    _assert_within_baseline("SUG-03", namespace_offenders(suggestion_subject), suggestion_baseline)


def test_the_class_the_method_and_the_point_agree(
    suggestion_subject: SuggestionSubject,
    suggestion_baseline: Mapping[str, FrozenSet[str]],
) -> None:
    _assert_within_baseline("SUG-04", naming_offenders(suggestion_subject), suggestion_baseline)


def test_suggestions_are_synchronous(suggestion_subject: SuggestionSubject) -> None:
    assert not async_offenders(suggestion_subject)


def test_a_capability_never_takes_a_suggestion(
    suggestion_subject: SuggestionSubject,
) -> None:
    assert not capability_parameter_offenders(suggestion_subject)


def test_a_collection_publishes_its_members(
    suggestion_subject: SuggestionSubject,
    suggestion_baseline: Mapping[str, FrozenSet[str]],
) -> None:
    _assert_within_baseline("SUG-07", collection_offenders(suggestion_subject), suggestion_baseline)


def test_a_suggestion_returns_a_value_not_a_boolean(
    suggestion_subject: SuggestionSubject,
    suggestion_baseline: Mapping[str, FrozenSet[str]],
) -> None:
    _assert_within_baseline(
        "SUG-08", bare_return_offenders(suggestion_subject), suggestion_baseline
    )
