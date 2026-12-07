# src/rhosocial/activerecord/testsuite/feature/rules/contracts/capability.py
"""Capability switches: bare reads, consulted at formatting time.

A dialect answers "can this be done" with switches (``supports_*``). Two claims
about them are checkable from source, and both are about *when* the answer is
read:

**A switch is a bare question.** It takes no arguments and returns a boolean.
A switch that takes a parameter is a policy decision in disguise -- the caller
would have to know which value to pass, which is the knowledge the switch exists
to provide.

**A switch is read while formatting, not while constructing.** An expression
collects its parameters at construction and asks no questions; the dialect
answers during rendering. A constructor that consults a capability has decided
that the dialect cannot do something before any dialect was asked to try, and
that decision is invisible to the caller who swaps dialects later.

What this cannot see: whether a formatter actually refuses when its switch is
False. That needs a node whose rendering the switch gates, and which node that
is differs per feature; the per-feature tests cover it where the feature is
defined.
"""

from __future__ import annotations

import ast
import hashlib
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Sequence, Set, Tuple

from .naming import is_abstract, module_of, source_files
from .subject import ExpressionSubject

#: Rules this module asserts. See ``rule_ids.py`` for what each claims,
#: which language facts it depends on, and where it is enforced.
RULE_IDS = (
    "GRP-10",
    "SW-01",
    "SW-02",
    "MG-01",
    "MG-02",
    "MG-03",
    "MG-04",
    "MG-05",
    "MG-06",
    "MG-07",
    "MG-08",
    "MG-09",
    "MG-10",
)

CAPABILITY_PREFIX = "supports_"


def _is_switch(node: ast.AST) -> bool:
    return isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith(
        CAPABILITY_PREFIX
    )


def _takes_arguments(node: ast.AST) -> bool:
    args = node.args
    if args.posonlyargs or args.args[1:] or args.vararg or args.kwonlyargs or args.kwarg:
        return True
    return False


def _mentions_capability(node: ast.AST) -> bool:
    """Whether a statement reads any ``supports_*`` switch."""
    for child in ast.walk(node):
        if isinstance(child, ast.Attribute) and child.attr.startswith(CAPABILITY_PREFIX):
            return True
        if isinstance(child, ast.Name) and child.id.startswith(CAPABILITY_PREFIX):
            return True
    return False


def _files(subject: ExpressionSubject) -> List[Tuple[Path, ast.AST]]:
    skip = set(subject.excluded_dirs) | set(subject.demonstration_dirs)
    found: List[Tuple[Path, ast.AST]] = []
    for root in subject.roots:
        for path in source_files(root.path):
            relative = path.relative_to(root.path)
            if skip & set(relative.parts):
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            except (OSError, SyntaxError, ValueError):
                continue
            found.append((relative, tree))
    return found


def switches_with_arguments(subject: ExpressionSubject) -> List[str]:
    """Capability switches that take parameters."""
    problems: List[str] = []
    for relative, tree in _files(subject):
        for node in ast.walk(tree):
            if _is_switch(node) and _takes_arguments(node):
                problems.append(
                    f"{relative.as_posix()}:{node.lineno}: {node.name} takes arguments"
                )
    return problems


def capability_read_at_construction(subject: ExpressionSubject) -> List[str]:
    """``__init__`` bodies that consult a capability switch."""
    problems: List[str] = []
    for relative, tree in _files(subject):
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if node.name != "__init__":
                continue
            for statement in node.body:
                if _mentions_capability(statement):
                    problems.append(
                        f"{relative.as_posix()}:{statement.lineno}: "
                        "capability read in __init__"
                    )
                    break
    return problems


def test_capability_switches_take_no_arguments(subject: ExpressionSubject) -> None:
    """A switch answers a question about the dialect, not about a value."""
    problems = switches_with_arguments(subject)
    assert not problems, "\n".join(problems)


def test_capabilities_are_read_when_formatting_not_before(subject: ExpressionSubject) -> None:
    """Constructing collects; formatting asks. A constructor that asks has
    already decided for a dialect it has not been given."""
    problems = capability_read_at_construction(subject)
    assert not problems, "\n".join(problems)


# ---- master-gate contract ------------------------------------------------ #
#
# A group is the unit a caller consults: a switch answers for the group as a
# whole, a validator refuses what the formatter cannot spell when the switch is
# closed, and every formatter in the group goes through that validator. The
# migration state, where a group has not yet declared its classification, is a
# finding rather than "no gate": a silent absence cannot be told apart from a
# decision nobody recorded.
#
# Everything below reads source. The rules describe the declaration a group
# makes; whether a closed gate really refuses at run time is a property of a
# node and stays with the per-feature tests.

GATE_MARKER = "__capability_gate__"
KIND_MARKER = "__capability_kind__"
GROUP_MARKER = "__capability_group__"
CONTAINER_KIND = "container"
DOMAIN_KIND = "domain"
GATE_VALIDATOR_SUFFIX = "_gate"
#: Member prefixes. ``format_method`` is the expression protocol's own hook,
#: not a formatter a dialect declares, so it is excluded from the formatter role.
FORMATTER_PREFIX = "format_"
EXPRESSION_FORMATTER = "format_method"
VALIDATOR_PREFIX = "validate_"
CAPABILITY_MARKERS = (GATE_MARKER, KIND_MARKER, GROUP_MARKER)

_MISSING = object()
_UNCLASSIFIED = "unclassified"
_CLASSIFICATION_GATE = "gate"
_CLASSIFICATION_NONE = "none"


class Finding(NamedTuple):
    """One rule violation: a stable baseline key plus the readable report."""

    key: str
    text: str


class _Method(NamedTuple):
    name: str
    node: ast.AST
    lineno: int


class _Provider(NamedTuple):
    """One class that declares a group's capability members."""

    module: str
    root_module: str
    relative: Path
    name: str
    group: str
    node: ast.ClassDef
    methods: Tuple[_Method, ...]
    markers: Dict[str, ast.AST]


class _Group(NamedTuple):
    """One resolved group: every provider class that shares its address."""

    module: str
    root_module: str
    relative: Path
    stem: str
    providers: Tuple[_Provider, ...]
    classification: str
    validator: Optional[str]
    marker_present: bool


# ---- source reading ------------------------------------------------------ #


def _module_files(subject: ExpressionSubject) -> List[Tuple[str, str, Path, ast.AST]]:
    """Every parsed module under the subject's roots, with its root module."""
    skip = set(subject.excluded_dirs) | set(subject.demonstration_dirs)
    found: List[Tuple[str, str, Path, ast.AST]] = []
    for root in subject.roots:
        for path in source_files(root.path):
            relative = path.relative_to(root.path)
            if skip & set(relative.parts):
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            except (OSError, SyntaxError, ValueError):
                continue
            found.append((root.module, module_of(root, relative), relative, tree))
    return found


def _literal(node: Optional[ast.AST]) -> Tuple[bool, object]:
    """Whether *node* is a literal constant, and its value."""
    if isinstance(node, ast.Constant):
        return True, node.value
    return False, _MISSING


def _markers(node: ast.ClassDef) -> Dict[str, ast.AST]:
    """The capability markers declared directly in this class body."""
    found: Dict[str, ast.AST] = {}
    for item in node.body:
        if isinstance(item, ast.Assign):
            for target in item.targets:
                if isinstance(target, ast.Name) and target.id in CAPABILITY_MARKERS:
                    found[target.id] = item.value
        elif (
            isinstance(item, ast.AnnAssign)
            and isinstance(item.target, ast.Name)
            and item.target.id in CAPABILITY_MARKERS
            and item.value is not None
        ):
            found[item.target.id] = item.value
    return found


def _methods(node: ast.ClassDef) -> Tuple[_Method, ...]:
    """Functions declared directly in this class body."""
    return tuple(
        _Method(item.name, item, item.lineno)
        for item in node.body
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
    )


def _strip_suffix(name: str, suffix: str) -> str:
    if name.endswith(suffix) and len(name) > len(suffix):
        return name[: -len(suffix)]
    return name


def _snake(name: str) -> str:
    """CamelCase to snake_case, without a regular expression."""
    pieces: List[str] = []
    for index, character in enumerate(name):
        if character.isupper():
            previous = name[index - 1] if index else ""
            following = name[index + 1] if index + 1 < len(name) else ""
            if index and (
                previous.islower()
                or previous.isdigit()
                or (previous.isupper() and following.islower())
            ):
                pieces.append("_")
            pieces.append(character.lower())
        else:
            pieces.append(character)
    return "".join(pieces)


def _leaf(relative: Path) -> str:
    """The module leaf a group address is derived from."""
    if relative.name == "__init__.py":
        return relative.parent.name
    return relative.stem


def _module_stem(relative: Path) -> str:
    """The module's contribution to a group address."""
    leaf = _leaf(relative)
    leaf = _strip_suffix(leaf, "_mixin")
    leaf = _strip_suffix(leaf, "_support")
    return leaf.rstrip("_")


def _class_stem(name: str) -> str:
    name = _strip_suffix(name, "Mixin")
    name = _strip_suffix(name, "Support")
    return _strip_suffix(_snake(name), "_")


def _group_stem(relative: Path, class_name: str, markers: Dict[str, ast.AST]) -> str:
    """The group address a provider class declares.

    ``__capability_group__`` wins: it is how a module that carries several
    domains, a renamed group or a split states its address without the address
    depending on the filename. Without it the module leaf is the default, and
    the class name is only a last resort for a module that carries no leaf of
    its own.
    """
    declared = markers.get(GROUP_MARKER)
    if declared is not None:
        ok, value = _literal(declared)
        if ok and isinstance(value, str) and value:
            return value
    stem = _module_stem(relative)
    if stem:
        return stem
    return _class_stem(class_name) or "unnamed"


def _is_name_object(relative: Path, class_name: str) -> bool:
    """Whether this provider renders a name rather than answering a capability."""
    leaf = _leaf(relative)
    spellings = [leaf, _strip_suffix(class_name, "Mixin"), _strip_suffix(class_name, "Support")]
    for spelling in spellings:
        stripped = _strip_suffix(_strip_suffix(spelling, "_mixin"), "_support")
        if stripped.endswith("_object"):
            return True
    parts = set(relative.parts)
    if leaf.startswith("object_") and {"mixins", "protocols"} & parts:
        return True
    return False


def _is_non_group_module(relative: Path) -> bool:
    """Language structure and retired machinery are not capability domains."""
    return _leaf(relative) in ("base", "exceptions", "capabilities", "capability_surface")


def _is_formatter(name: str) -> bool:
    return name.startswith(FORMATTER_PREFIX) and name != EXPRESSION_FORMATTER


def _has_capability_member(methods: Sequence[_Method]) -> bool:
    """A provider answers a capability question or renders its members."""
    for method in methods:
        if method.name.startswith(CAPABILITY_PREFIX):
            return True
        if _is_formatter(method.name):
            return True
    return False


def _is_dialect_class(name: str) -> bool:
    """A composition class inherits a group; it is not a provider of one."""
    return name.endswith("Dialect")


def _is_provider_class(name: str, markers: Dict[str, ast.AST]) -> bool:
    """Whether a class plays a group's role rather than being a consumer.

    A group is declared by the mixin or protocol that owns the members. A
    composition class (``Dialect``) and a manager built on top of one inherit a
    group; their overridden switches are checked as overrides, not as a second
    declaration of the group. A class that names its group explicitly is a
    provider whatever it is called.
    """
    if GROUP_MARKER in markers:
        return True
    return name.endswith(("Mixin", "Support", "Protocol"))


def _providers(subject: ExpressionSubject) -> List[_Provider]:
    """Every class that declares capability members under the subject."""
    found: List[_Provider] = []
    for root_module, module, relative, tree in _module_files(subject):
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            if _is_dialect_class(node.name):
                continue
            methods = _methods(node)
            if not _has_capability_member(methods):
                continue
            if is_abstract(node):
                continue
            if _is_name_object(relative, node.name):
                continue
            if _is_non_group_module(relative):
                continue
            markers = _markers(node)
            if not _is_provider_class(node.name, markers):
                continue
            found.append(
                _Provider(
                    module=module,
                    root_module=root_module,
                    relative=relative,
                    name=node.name,
                    group=_group_stem(relative, node.name, markers),
                    node=node,
                    methods=methods,
                    markers=markers,
                )
            )
    return found


def _gate_values(providers: Sequence[_Provider]) -> List[object]:
    """Gate marker values, with ``_MISSING`` for a non-literal declaration."""
    values: List[object] = []
    for provider in providers:
        marker = provider.markers.get(GATE_MARKER)
        if marker is None:
            continue
        ok, value = _literal(marker)
        values.append(value if ok else _MISSING)
    return values


def _classify(stem: str, providers: Sequence[_Provider]) -> Tuple[str, Optional[str], bool]:
    """The group's classification, gate validator and marker presence."""
    marker_present = any(GATE_MARKER in provider.markers for provider in providers)
    kinds: List[object] = []
    for provider in providers:
        marker = provider.markers.get(KIND_MARKER)
        if marker is None:
            continue
        ok, value = _literal(marker)
        kinds.append(value if ok else _MISSING)
    if any(kind == CONTAINER_KIND for kind in kinds):
        return CONTAINER_KIND, None, marker_present
    values = _gate_values(providers)
    if not values:
        return _UNCLASSIFIED, None, False
    strings = [value for value in values if isinstance(value, str) and value]
    truthy = [value for value in values if value is True]
    falsy = [value for value in values if value is False]
    if strings:
        return _CLASSIFICATION_GATE, strings[-1], True
    if truthy:
        return _CLASSIFICATION_GATE, "validate_" + stem + GATE_VALIDATOR_SUFFIX, True
    if falsy and len(falsy) == len(values):
        return _CLASSIFICATION_NONE, None, True
    return _UNCLASSIFIED, None, True


def _groups(subject: ExpressionSubject) -> List[_Group]:
    """All provider groups, resolved by module and stable group address."""
    providers = _providers(subject)
    buckets: Dict[Tuple[str, str], List[_Provider]] = {}
    for provider in providers:
        buckets.setdefault((provider.module, provider.group), []).append(provider)
    groups: List[_Group] = []
    for (module, stem), members in sorted(buckets.items()):
        classification, validator, marker_present = _classify(stem, members)
        groups.append(
            _Group(
                module=module,
                root_module=members[0].root_module,
                relative=members[0].relative,
                stem=stem,
                providers=tuple(members),
                classification=classification,
                validator=validator,
                marker_present=marker_present,
            )
        )
    return groups


# ---- findings and baseline ------------------------------------------------ #


def _provider_digest(module: str) -> str:
    """A stable tag over the provider's dotted name, unique but name-free."""
    return hashlib.sha256(module.encode("utf-8")).hexdigest()[:12]


def _detail_digest(detail: str) -> str:
    """The baseline form of a detail, so a member name cannot leak its owner."""
    return hashlib.sha256(detail.encode("utf-8")).hexdigest()[:12]


def _finding(rule: str, root_module: str, relative: Path, detail: str) -> Finding:
    key = "|".join(
        (
            rule,
            relative.as_posix(),
            _detail_digest(detail),
            _provider_digest(root_module),
        )
    )
    return Finding(key, "{0}: {1} ({2})".format(relative.as_posix(), detail, rule))


def _unique(findings: Sequence[Finding]) -> List[Finding]:
    seen: Dict[str, Finding] = {}
    for finding in findings:
        seen.setdefault(finding.key, finding)
    return sorted(seen.values(), key=lambda finding: finding.key)


def _string_constants(node: ast.AST) -> List[str]:
    return [
        child.value
        for child in ast.walk(node)
        if isinstance(child, ast.Constant) and isinstance(child.value, str)
    ]


def _builds_capability_name(node: ast.AST) -> bool:
    """Whether a string expression names a switch or validator dynamically."""
    for value in _string_constants(node):
        if value.startswith(CAPABILITY_PREFIX) or value.startswith(VALIDATOR_PREFIX):
            return True
    return False


def _is_capability_expression(node: ast.AST) -> bool:
    """Whether an attribute expression names or builds a capability member."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value.startswith(CAPABILITY_PREFIX) or node.value.startswith(VALIDATOR_PREFIX)
    if isinstance(node, (ast.JoinedStr, ast.BinOp)):
        return _builds_capability_name(node)
    return False


def _name_suggests_gate(node: ast.AST) -> bool:
    for name in ("support", "gate", "validator"):
        if isinstance(node, ast.Name) and name in node.id:
            return True
    return False


def _calls_self(node: ast.AST, name: str) -> bool:
    """Whether the body directly calls ``self.<name>(...)``."""
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        func = child.func
        if (
            isinstance(func, ast.Attribute)
            and isinstance(func.value, ast.Name)
            and func.value.id == "self"
            and func.attr == name
        ):
            return True
    return False


def _reads_name(node: ast.AST, name: str) -> bool:
    """Whether the body reads ``self.<name>`` (or the bare name)."""
    for child in ast.walk(node):
        if isinstance(child, ast.Attribute) and child.attr == name:
            return True
        if isinstance(child, ast.Name) and child.id == name:
            return True
    return False


def _valid_group_id(value: str) -> bool:
    if not value or value.startswith("_"):
        return False
    for character in value:
        if not (character.islower() or character.isdigit() or character == "_"):
            return False
    return True


# ---- MG-01: every group is classified ------------------------------------ #


def gate_classification_offenders(subject: ExpressionSubject) -> List[Finding]:
    """A group with no gate / no-gate / container decision is a finding."""
    findings: List[Finding] = []
    for group in _groups(subject):
        if group.classification == _UNCLASSIFIED:
            findings.append(
                _finding(
                    "MG-01",
                    group.root_module,
                    group.relative,
                    "group {0} has no gate or container classification".format(group.stem),
                )
            )
    return _unique(findings)


# ---- MG-02: gate discovery is direct, never dynamic ---------------------- #


def gate_dispatch_offenders(subject: ExpressionSubject) -> List[Finding]:
    """No ``getattr``/name building for gate members; no switch bypass."""
    findings: List[Finding] = []
    for group in _groups(subject):
        for provider in group.providers:
            for method in provider.methods:
                for child in ast.walk(method.node):
                    if isinstance(child, ast.Call):
                        func = child.func
                        if isinstance(func, ast.Name) and func.id in ("getattr", "hasattr"):
                            if len(child.args) >= 2 and _is_capability_expression(child.args[1]):
                                findings.append(
                                    _finding(
                                        "MG-02",
                                        group.root_module,
                                        group.relative,
                                        "{0} fetches a gate name dynamically".format(method.name),
                                    )
                                )
                    if isinstance(child, (ast.JoinedStr, ast.BinOp)) and _builds_capability_name(
                        child
                    ):
                        findings.append(
                            _finding(
                                "MG-02",
                                group.root_module,
                                group.relative,
                                "{0} builds a gate name dynamically".format(method.name),
                            )
                        )
        if group.classification == _CLASSIFICATION_GATE:
            switch = CAPABILITY_PREFIX + group.stem
            for provider in group.providers:
                for method in provider.methods:
                    if _is_formatter(method.name) and _calls_self(method.node, switch):
                        findings.append(
                            _finding(
                                "MG-02",
                                group.root_module,
                                group.relative,
                                "{0} calls the gate switch instead of its validator".format(
                                    method.name
                                ),
                            )
                        )
    return _unique(findings)


# ---- MG-03: the switch and its validator live in the group --------------- #


def gate_switch_offenders(subject: ExpressionSubject) -> List[Finding]:
    """One parameterless switch and one validator that reads it, both in-group."""
    findings: List[Finding] = []
    for group in _groups(subject):
        switch = CAPABILITY_PREFIX + group.stem
        declarations = [
            (provider, method)
            for provider in group.providers
            for method in provider.methods
            if method.name == switch
        ]
        if group.classification == _CLASSIFICATION_GATE and not declarations:
            findings.append(
                _finding(
                    "MG-03",
                    group.root_module,
                    group.relative,
                    "gate {0} declares no switch {1}".format(group.stem, switch),
                )
            )
        if len(declarations) > 1:
            findings.append(
                _finding(
                    "MG-03",
                    group.root_module,
                    group.relative,
                    "gate {0} declares {1} switches".format(group.stem, len(declarations)),
                )
            )
        for _, method in declarations:
            if _takes_arguments(method.node):
                findings.append(
                    _finding(
                        "MG-03",
                        group.root_module,
                        group.relative,
                        "switch {0} takes arguments".format(switch),
                    )
                )
        if group.classification != _CLASSIFICATION_GATE:
            continue
        validator = group.validator or ""
        if not validator.startswith(VALIDATOR_PREFIX):
            findings.append(
                _finding(
                    "MG-03",
                    group.root_module,
                    group.relative,
                    "gate {0} names a non-validator {1}".format(group.stem, validator),
                )
            )
            continue
        validators = [
            (provider, method)
            for provider in group.providers
            for method in provider.methods
            if method.name == validator
        ]
        if not validators:
            findings.append(
                _finding(
                    "MG-03",
                    group.root_module,
                    group.relative,
                    "gate validator {0} is not declared in the group".format(validator),
                )
            )
            continue
        if len(validators) > 1:
            findings.append(
                _finding(
                    "MG-03",
                    group.root_module,
                    group.relative,
                    "gate validator {0} has {1} declarations".format(validator, len(validators)),
                )
            )
        for _, method in validators:
            if not _reads_name(method.node, switch):
                findings.append(
                    _finding(
                        "MG-03",
                        group.root_module,
                        group.relative,
                        "gate validator {0} does not read {1}".format(validator, switch),
                    )
                )
    return _unique(findings)


# ---- MG-04: every formatter goes through the gate ------------------------ #


def gate_coverage_offenders(subject: ExpressionSubject) -> List[Finding]:
    """Every formatter in a gated group calls the group's gate validator."""
    findings: List[Finding] = []
    for group in _groups(subject):
        if group.classification != _CLASSIFICATION_GATE:
            continue
        validator = group.validator or ""
        for provider in group.providers:
            for method in provider.methods:
                if not _is_formatter(method.name):
                    continue
                if not _calls_self(method.node, validator):
                    findings.append(
                        _finding(
                            "MG-04",
                            group.root_module,
                            group.relative,
                            "formatter {0} does not call {1}".format(method.name, validator),
                        )
                    )
    return _unique(findings)


# ---- MG-05: a container declares no gate --------------------------------- #


def container_gate_offenders(subject: ExpressionSubject) -> List[Finding]:
    """A container answers no single question, so it carries no gate."""
    findings: List[Finding] = []
    for group in _groups(subject):
        if group.classification != CONTAINER_KIND:
            continue
        for provider in group.providers:
            if GATE_MARKER in provider.markers:
                findings.append(
                    _finding(
                        "MG-05",
                        group.root_module,
                        group.relative,
                        "container {0} declares a gate marker".format(group.stem),
                    )
                )
        derived = "validate_" + group.stem + GATE_VALIDATOR_SUFFIX
        for provider in group.providers:
            if any(method.name == derived for method in provider.methods):
                findings.append(
                    _finding(
                        "MG-05",
                        group.root_module,
                        group.relative,
                        "container {0} declares a gate validator".format(group.stem),
                    )
                )
    return _unique(findings)


# ---- MG-06: no pseudo-gates outside the owning group -------------------- #


def pseudo_gate_offenders(subject: ExpressionSubject) -> List[Finding]:
    """Gate members are declared once, by the group whose address they spell."""
    findings: List[Finding] = []
    groups = _groups(subject)
    stems = {group.stem for group in groups}
    validators: Dict[str, Set[str]] = {}
    for group in groups:
        for provider in group.providers:
            for method in provider.methods:
                if not (
                    method.name.startswith(VALIDATOR_PREFIX)
                    and method.name.endswith(GATE_VALIDATOR_SUFFIX)
                ):
                    continue
                inner = method.name[len(VALIDATOR_PREFIX) : -len(GATE_VALIDATOR_SUFFIX)]
                if inner != group.stem:
                    findings.append(
                        _finding(
                            "MG-06",
                            group.root_module,
                            group.relative,
                            "validator {0} belongs to another group".format(method.name),
                        )
                    )
                validators.setdefault(method.name, set()).add(group.module)
        for provider in group.providers:
            for method in provider.methods:
                if not method.name.startswith(CAPABILITY_PREFIX):
                    continue
                borrowed = method.name[len(CAPABILITY_PREFIX) :]
                if borrowed in stems and borrowed != group.stem:
                    findings.append(
                        _finding(
                            "MG-06",
                            group.root_module,
                            group.relative,
                            "switch {0} is borrowed by group {1}".format(method.name, group.stem),
                        )
                    )
    for name, modules in sorted(validators.items()):
        if len(modules) > 1:
            for group in groups:
                if group.module in modules:
                    findings.append(
                        _finding(
                            "MG-06",
                            group.root_module,
                            group.relative,
                            "gate validator {0} has providers in several modules".format(name),
                        )
                    )
    by_stem: Dict[str, Set[str]] = {}
    for group in groups:
        by_stem.setdefault(group.stem, set()).add(group.module)
    for stem, modules in sorted(by_stem.items()):
        if len(modules) > 1:
            for group in groups:
                if group.stem == stem:
                    findings.append(
                        _finding(
                            "MG-06",
                            group.root_module,
                            group.relative,
                            "group {0} is claimed by several modules".format(stem),
                        )
                    )
    return _unique(findings)


# ---- MG-07: an override keeps the group's validator ---------------------- #


def _dialect_classes(subject: ExpressionSubject) -> List[Tuple[str, Path, ast.ClassDef]]:
    found: List[Tuple[str, Path, ast.ClassDef]] = []
    for root_module, _module, relative, tree in _module_files(subject):
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and _is_dialect_class(node.name):
                found.append((root_module, relative, node))
    return found


def override_gate_offenders(subject: ExpressionSubject) -> List[Finding]:
    """A redefined validator still reads the switch the override replaced.

    A class that only overrides the switch and defines no validator inherits
    the group's validator, and the direct ``self.<switch>()`` call inside that
    validator resolves to the override. That inheritance is the safe shape and
    is not a finding.
    """
    findings: List[Finding] = []
    gates: Dict[str, Tuple[str, str]] = {}
    for group in _groups(subject):
        if group.classification != _CLASSIFICATION_GATE or not group.validator:
            continue
        gates[group.stem] = (CAPABILITY_PREFIX + group.stem, group.validator)
    for root_module, relative, node in _dialect_classes(subject):
        methods = _methods(node)
        by_name = {method.name: method for method in methods}
        for switch, validator in sorted(gates.values()):
            if validator not in by_name:
                continue
            if not _reads_name(by_name[validator].node, switch):
                findings.append(
                    _finding(
                        "MG-07",
                        root_module,
                        relative,
                        "override of {0} does not read {1}".format(validator, switch),
                    )
                )
    return _unique(findings)


# ---- MG-08: the markers are literals ------------------------------------- #


def marker_literal_offenders(subject: ExpressionSubject) -> List[Finding]:
    """Classification is declared as a literal, not computed at import time."""
    findings: List[Finding] = []
    for provider in _providers(subject):
        for marker_name in CAPABILITY_MARKERS:
            marker = provider.markers.get(marker_name)
            if marker is None:
                continue
            ok, value = _literal(marker)
            if not ok:
                findings.append(
                    _finding(
                        "MG-08",
                        provider.root_module,
                        provider.relative,
                        "{0} is not a literal".format(marker_name),
                    )
                )
                continue
            if marker_name == GATE_MARKER:
                if isinstance(value, bool):
                    continue
                if isinstance(value, str) and value:
                    continue
            elif marker_name == KIND_MARKER:
                if value in (CONTAINER_KIND, DOMAIN_KIND):
                    continue
            elif marker_name == GROUP_MARKER:
                if isinstance(value, str) and value.strip():
                    continue
            findings.append(
                _finding(
                    "MG-08",
                    provider.root_module,
                    provider.relative,
                    "{0} has an invalid literal value".format(marker_name),
                )
            )
    return _unique(findings)


# ---- MG-09: group identity and classification agree --------------------- #


def group_identity_offenders(subject: ExpressionSubject) -> List[Finding]:
    """An explicit group id is a stable address; classification is single."""
    findings: List[Finding] = []
    groups = _groups(subject)
    for group in groups:
        for provider in group.providers:
            marker = provider.markers.get(GROUP_MARKER)
            if marker is None:
                continue
            ok, value = _literal(marker)
            if ok and isinstance(value, str) and not _valid_group_id(value):
                findings.append(
                    _finding(
                        "MG-09",
                        group.root_module,
                        group.relative,
                        "group id {0} is not a stable lower-case address".format(value),
                    )
                )
        gate_values = _gate_values(group.providers)
        has_gate = any(isinstance(value, str) or value is True for value in gate_values)
        has_none = any(value is False for value in gate_values)
        if has_gate and has_none:
            findings.append(
                _finding(
                    "MG-09",
                    group.root_module,
                    group.relative,
                    "group {0} declares both gated and ungated".format(group.stem),
                )
            )
        if group.classification == CONTAINER_KIND:
            for provider in group.providers:
                if GATE_MARKER in provider.markers:
                    findings.append(
                        _finding(
                            "MG-09",
                            group.root_module,
                            group.relative,
                            "container {0} also declares a gate".format(group.stem),
                        )
                    )
    return _unique(findings)


# ---- MG-10: no shape test decides a group ------------------------------- #


def _shape_name(node: ast.AST) -> bool:
    name = ""
    if isinstance(node, ast.Name):
        name = node.id
    elif isinstance(node, ast.Attribute):
        name = node.attr
    for suffix in ("Support", "Mixin", "Protocol"):
        if name.endswith(suffix):
            return True
    return False


def shape_test_offenders(subject: ExpressionSubject) -> List[Finding]:
    """A group is decided by declaration and composition, never by shape."""
    findings: List[Finding] = []
    for group in _groups(subject):
        for provider in group.providers:
            for method in provider.methods:
                for child in ast.walk(method.node):
                    if not isinstance(child, ast.Call):
                        continue
                    func = child.func
                    if isinstance(func, ast.Name) and func.id in ("hasattr", "getattr"):
                        if len(child.args) >= 2 and (
                            _is_capability_expression(child.args[1])
                            or _name_suggests_gate(child.args[1])
                        ):
                            findings.append(
                                _finding(
                                    "MG-10",
                                    group.root_module,
                                    group.relative,
                                    "{0} probes a member by shape".format(method.name),
                                )
                            )
                    if isinstance(func, ast.Name) and func.id in ("isinstance", "issubclass"):
                        if (
                            len(child.args) >= 2
                            and _shape_name(child.args[1])
                            and isinstance(child.args[0], ast.Name)
                            and child.args[0].id in ("self", "dialect", "cls")
                        ):
                            findings.append(
                                _finding(
                                    "MG-10",
                                    group.root_module,
                                    group.relative,
                                    "{0} decides a group by isinstance".format(method.name),
                                )
                            )
    return _unique(findings)


# ---- the migration baseline --------------------------------------------- #
#
# Migration baseline: the violations measured across every provider tree when
# the master-gate contract was added. The core framework and the backends are
# being changed in parallel, so every rule here fails today; the entries pin
# exactly the current state. A new violation fails. A pinned entry that stops
# being measured is left alone on purpose: fixing a group in another branch
# must not make this contract a lockstep gate, and clearing the entry is
# maintenance rather than evidence of a regression.
#
# Each entry is ``<rule>|<relative path>|<detail digest>|<provider digest>``.
# Both digests are stable over the detail and the provider's dotted package
# name, so the baseline is unique per provider without spelling any provider's
# name in this repository. See ``_detail_digest`` and ``_provider_digest``.
MIGRATION_BASELINE: Tuple[str, ...] = (
    "MG-01|alter_table_modifier.py|b1353beb6886|e13e9cebbdb2",
    "MG-01|dialect/mixins/advanced_grouping_mixin.py|624a03ddfaa0|54bc3970d37e",
    "MG-01|dialect/mixins/array.py|42f682e41726|54bc3970d37e",
    "MG-01|dialect/mixins/auto_increment.py|84f4536334ee|54bc3970d37e",
    "MG-01|dialect/mixins/collation.py|cdd2d878e359|54bc3970d37e",
    "MG-01|dialect/mixins/column_attribute_mixin.py|f9b6815f3ce1|54bc3970d37e",
    "MG-01|dialect/mixins/constraint.py|626485ac56b1|54bc3970d37e",
    "MG-01|dialect/mixins/cte.py|6c383656574c|54bc3970d37e",
    "MG-01|dialect/mixins/data_type.py|6be539a7c3db|54bc3970d37e",
    "MG-01|dialect/mixins/database_assigned_column_mixin.py|6fe5d3bc916f|54bc3970d37e",
    "MG-01|dialect/mixins/datetime.py|28f0d0eba31f|54bc3970d37e",
    "MG-01|dialect/mixins/ddl_column.py|f9c9158d4bd1|54bc3970d37e",
    "MG-01|dialect/mixins/ddl_comment.py|021f133c0ec3|54bc3970d37e",
    "MG-01|dialect/mixins/ddl_database.py|dc9ca9a3e301|54bc3970d37e",
    "MG-01|dialect/mixins/ddl_domain.py|7f0d3f0f607f|54bc3970d37e",
    "MG-01|dialect/mixins/ddl_index.py|26790b265882|54bc3970d37e",
    "MG-01|dialect/mixins/ddl_routine.py|8fc422053d4e|54bc3970d37e",
    "MG-01|dialect/mixins/ddl_schema.py|16a18540ed08|54bc3970d37e",
    "MG-01|dialect/mixins/ddl_table.py|38b74d272102|54bc3970d37e",
    "MG-01|dialect/mixins/ddl_trigger.py|35ed91c99d0c|54bc3970d37e",
    "MG-01|dialect/mixins/ddl_type.py|a4b4d57a3b1a|54bc3970d37e",
    "MG-01|dialect/mixins/ddl_view.py|890dfbac09a1|54bc3970d37e",
    "MG-01|dialect/mixins/dml.py|88079130aa68|54bc3970d37e",
    "MG-01|dialect/mixins/dql.py|71d969e2606d|54bc3970d37e",
    "MG-01|dialect/mixins/dql_order_mixin.py|e6abb4a74474|54bc3970d37e",
    "MG-01|dialect/mixins/explain.py|c25033c036f4|54bc3970d37e",
    "MG-01|dialect/mixins/expression.py|2305bc362aae|54bc3970d37e",
    "MG-01|dialect/mixins/filter_clause_mixin.py|bf1ad4d5036d|54bc3970d37e",
    "MG-01|dialect/mixins/function_call.py|3ff7974f663e|54bc3970d37e",
    "MG-01|dialect/mixins/generated_column.py|78fa7d748a93|54bc3970d37e",
    "MG-01|dialect/mixins/graph.py|a1537a7ee26b|54bc3970d37e",
    "MG-01|dialect/mixins/ilike.py|19dc57e137bd|54bc3970d37e",
    "MG-01|dialect/mixins/join.py|35c67bdf4f91|54bc3970d37e",
    "MG-01|dialect/mixins/json.py|bc1efff65f16|54bc3970d37e",
    "MG-01|dialect/mixins/locking_mixin.py|b40b9f7348b1|54bc3970d37e",
    "MG-01|dialect/mixins/merge.py|bdf816b9fc1e|54bc3970d37e",
    "MG-01|dialect/mixins/ordered_set_aggregation_mixin.py|ff41c90d11ca|54bc3970d37e",
    "MG-01|dialect/mixins/partition.py|04800b770eb4|54bc3970d37e",
    "MG-01|dialect/mixins/pivot.py|2ed9074e1f42|54bc3970d37e",
    "MG-01|dialect/mixins/predicate.py|7b38b3dc295a|54bc3970d37e",
    "MG-01|dialect/mixins/qualify_clause_mixin.py|92aeda208604|54bc3970d37e",
    "MG-01|dialect/mixins/relation_source.py|d38dab8c69fb|54bc3970d37e",
    "MG-01|dialect/mixins/schema_namespace.py|a51eeee90063|54bc3970d37e",
    "MG-01|dialect/mixins/set_operation.py|24c4b4e03cae|54bc3970d37e",
    "MG-01|dialect/mixins/string_ops.py|f46c7fd17167|54bc3970d37e",
    "MG-01|dialect/mixins/temporal.py|4e2a6f0600d9|54bc3970d37e",
    "MG-01|dialect/mixins/timestamp_mixin.py|415e0802d9df|54bc3970d37e",
    "MG-01|dialect/mixins/transaction.py|6808e49a9cc7|54bc3970d37e",
    "MG-01|dialect/mixins/transactional_d_d_l_mixin.py|9303d47a5000|54bc3970d37e",
    "MG-01|dialect/mixins/trim.py|dece41753aad|54bc3970d37e",
    "MG-01|dialect/mixins/truncate.py|9b51168b8bc2|54bc3970d37e",
    "MG-01|dialect/mixins/upsert.py|fd6c96f9399e|54bc3970d37e",
    "MG-01|dialect/mixins/uuid.py|137ba7eba616|54bc3970d37e",
    "MG-01|dialect/mixins/wildcard_mixin.py|80805d9362b5|54bc3970d37e",
    "MG-01|dialect/mixins/window.py|025de9de2e20|54bc3970d37e",
    "MG-01|dialect/mixins/xml.py|cdef34f4da95|54bc3970d37e",
    "MG-01|mixins/admin.py|940ba1593fa2|075ab22c2bc7",
    "MG-01|mixins/admin.py|940ba1593fa2|fed49783df87",
    "MG-01|mixins/advanced_grouping.py|624a03ddfaa0|3fe79cb26f54",
    "MG-01|mixins/analyze.py|6d80106529c8|02b2d5031ea5",
    "MG-01|mixins/array.py|42f682e41726|075ab22c2bc7",
    "MG-01|mixins/array.py|42f682e41726|412f6f51ccc5",
    "MG-01|mixins/array.py|42f682e41726|422361f2e274",
    "MG-01|mixins/array.py|42f682e41726|6522578e8c65",
    "MG-01|mixins/auto_increment.py|84f4536334ee|075ab22c2bc7",
    "MG-01|mixins/auto_increment.py|84f4536334ee|3fe79cb26f54",
    "MG-01|mixins/auto_increment.py|84f4536334ee|9f2f66cd436a",
    "MG-01|mixins/blob.py|47f9533cba22|422361f2e274",
    "MG-01|mixins/charset_collation.py|4e2399a7d071|6522578e8c65",
    "MG-01|mixins/charset_collation.py|4e2399a7d071|fed49783df87",
    "MG-01|mixins/clone.py|3347566769f0|412f6f51ccc5",
    "MG-01|mixins/collation.py|cdd2d878e359|02b2d5031ea5",
    "MG-01|mixins/collation.py|cdd2d878e359|075ab22c2bc7",
    "MG-01|mixins/collation.py|cdd2d878e359|412f6f51ccc5",
    "MG-01|mixins/collation.py|cdd2d878e359|422361f2e274",
    "MG-01|mixins/collation.py|cdd2d878e359|9f2f66cd436a",
    "MG-01|mixins/collation.py|cdd2d878e359|e13e9cebbdb2",
    "MG-01|mixins/column.py|5bbdf5a9657c|02b2d5031ea5",
    "MG-01|mixins/column.py|5bbdf5a9657c|075ab22c2bc7",
    "MG-01|mixins/column.py|5bbdf5a9657c|fed49783df87",
    "MG-01|mixins/columnstore.py|1e8c79bcdb82|e13e9cebbdb2",
    "MG-01|mixins/comment.py|e14f52e838f2|02b2d5031ea5",
    "MG-01|mixins/comment.py|e14f52e838f2|422361f2e274",
    "MG-01|mixins/constraint.py|626485ac56b1|02b2d5031ea5",
    "MG-01|mixins/constraint.py|626485ac56b1|075ab22c2bc7",
    "MG-01|mixins/constraint.py|626485ac56b1|3fe79cb26f54",
    "MG-01|mixins/constraint.py|626485ac56b1|412f6f51ccc5",
    "MG-01|mixins/constraint.py|626485ac56b1|422361f2e274",
    "MG-01|mixins/constraint.py|626485ac56b1|e13e9cebbdb2",
    "MG-01|mixins/constraint.py|626485ac56b1|fed49783df87",
    "MG-01|mixins/constraint_state.py|4753e398d98f|02b2d5031ea5",
    "MG-01|mixins/cte.py|6c383656574c|075ab22c2bc7",
    "MG-01|mixins/cte.py|6c383656574c|3fe79cb26f54",
    "MG-01|mixins/cte.py|6c383656574c|422361f2e274",
    "MG-01|mixins/cte.py|6c383656574c|6522578e8c65",
    "MG-01|mixins/cte.py|6c383656574c|9f2f66cd436a",
    "MG-01|mixins/cte.py|6c383656574c|e13e9cebbdb2",
    "MG-01|mixins/cte.py|6c383656574c|fed49783df87",
    "MG-01|mixins/data_type.py|6be539a7c3db|3fe79cb26f54",
    "MG-01|mixins/data_type.py|6be539a7c3db|412f6f51ccc5",
    "MG-01|mixins/data_type.py|6be539a7c3db|9f2f66cd436a",
    "MG-01|mixins/database.py|7a9514d0e49e|422361f2e274",
    "MG-01|mixins/database_assigned_column.py|6fe5d3bc916f|14c5b79e0ace",
    "MG-01|mixins/database_assigned_column.py|6fe5d3bc916f|412f6f51ccc5",
    "MG-01|mixins/database_assigned_column.py|6fe5d3bc916f|72f4ff4a9bd8",
    "MG-01|mixins/database_link.py|b0af9eba7c8f|02b2d5031ea5",
    "MG-01|mixins/datetime.py|28f0d0eba31f|075ab22c2bc7",
    "MG-01|mixins/datetime.py|28f0d0eba31f|3fe79cb26f54",
    "MG-01|mixins/datetime.py|28f0d0eba31f|412f6f51ccc5",
    "MG-01|mixins/datetime.py|28f0d0eba31f|422361f2e274",
    "MG-01|mixins/datetime.py|28f0d0eba31f|6522578e8c65",
    "MG-01|mixins/datetime.py|28f0d0eba31f|72f4ff4a9bd8",
    "MG-01|mixins/datetime.py|28f0d0eba31f|9f2f66cd436a",
    "MG-01|mixins/datetime.py|28f0d0eba31f|e13e9cebbdb2",
    "MG-01|mixins/datetime.py|28f0d0eba31f|fed49783df87",
    "MG-01|mixins/datetime_op.py|7b9d7abf85b1|02b2d5031ea5",
    "MG-01|mixins/ddl.py|087e368eb814|412f6f51ccc5",
    "MG-01|mixins/ddl/admin.py|940ba1593fa2|6522578e8c65",
    "MG-01|mixins/ddl/cluster.py|3dc0f736c052|9f2f66cd436a",
    "MG-01|mixins/ddl/collation.py|cdd2d878e359|9f2f66cd436a",
    "MG-01|mixins/ddl/column.py|5bbdf5a9657c|9f2f66cd436a",
    "MG-01|mixins/ddl/comment.py|e14f52e838f2|9f2f66cd436a",
    "MG-01|mixins/ddl/constraint.py|626485ac56b1|6522578e8c65",
    "MG-01|mixins/ddl/constraint.py|626485ac56b1|9f2f66cd436a",
    "MG-01|mixins/ddl/domain.py|e6f377decb42|9f2f66cd436a",
    "MG-01|mixins/ddl/foreign_table.py|57a92f2a234b|9f2f66cd436a",
    "MG-01|mixins/ddl/index.py|84bfd0be7524|9f2f66cd436a",
    "MG-01|mixins/ddl/maintenance.py|c95ae3a04655|6522578e8c65",
    "MG-01|mixins/ddl/partition.py|04800b770eb4|9f2f66cd436a",
    "MG-01|mixins/ddl/policy.py|4c05f96dca83|9f2f66cd436a",
    "MG-01|mixins/ddl/publication.py|0d8c5e1ca2e8|9f2f66cd436a",
    "MG-01|mixins/ddl/repack.py|43da92c43590|9f2f66cd436a",
    "MG-01|mixins/ddl/rls_config.py|449ba40f9c87|9f2f66cd436a",
    "MG-01|mixins/ddl/routine.py|6e639cd96fda|6522578e8c65",
    "MG-01|mixins/ddl/routine.py|6e639cd96fda|9f2f66cd436a",
    "MG-01|mixins/ddl/table_settings.py|9b7ffc4a0dac|9f2f66cd436a",
    "MG-01|mixins/ddl/trigger.py|bcc0948210c1|9f2f66cd436a",
    "MG-01|mixins/ddl/type.py|95822f6c13a2|9f2f66cd436a",
    "MG-01|mixins/ddl_alter_modifiers.py|8f15c954f1c4|fed49783df87",
    "MG-01|mixins/ddl_alter_table_modifier.py|b64fc50d7b08|422361f2e274",
    "MG-01|mixins/ddl_alter_table_options.py|1f125b157706|6522578e8c65",
    "MG-01|mixins/ddl_alter_table_options.py|1f125b157706|fed49783df87",
    "MG-01|mixins/ddl_column.py|f9c9158d4bd1|02b2d5031ea5",
    "MG-01|mixins/ddl_column.py|f9c9158d4bd1|075ab22c2bc7",
    "MG-01|mixins/ddl_column.py|f9c9158d4bd1|3fe79cb26f54",
    "MG-01|mixins/ddl_column.py|f9c9158d4bd1|6522578e8c65",
    "MG-01|mixins/ddl_column.py|f9c9158d4bd1|72f4ff4a9bd8",
    "MG-01|mixins/ddl_column.py|f9c9158d4bd1|fed49783df87",
    "MG-01|mixins/ddl_comment.py|021f133c0ec3|075ab22c2bc7",
    "MG-01|mixins/ddl_constraint_modify.py|2ffa1f2f476f|075ab22c2bc7",
    "MG-01|mixins/ddl_database.py|dc9ca9a3e301|02b2d5031ea5",
    "MG-01|mixins/ddl_database.py|dc9ca9a3e301|075ab22c2bc7",
    "MG-01|mixins/ddl_database.py|dc9ca9a3e301|412f6f51ccc5",
    "MG-01|mixins/ddl_database.py|dc9ca9a3e301|6522578e8c65",
    "MG-01|mixins/ddl_database.py|dc9ca9a3e301|9f2f66cd436a",
    "MG-01|mixins/ddl_database.py|dc9ca9a3e301|e13e9cebbdb2",
    "MG-01|mixins/ddl_database.py|dc9ca9a3e301|fed49783df87",
    "MG-01|mixins/ddl_extras.py|8dcc1bfb61c3|e13e9cebbdb2",
    "MG-01|mixins/ddl_rename_table.py|42bb84bd0c64|075ab22c2bc7",
    "MG-01|mixins/ddl_rename_table.py|42bb84bd0c64|fed49783df87",
    "MG-01|mixins/ddl_sequence.py|830e236f7563|14c5b79e0ace",
    "MG-01|mixins/ddl_table.py|38b74d272102|02b2d5031ea5",
    "MG-01|mixins/ddl_table.py|38b74d272102|075ab22c2bc7",
    "MG-01|mixins/ddl_table.py|38b74d272102|3fe79cb26f54",
    "MG-01|mixins/ddl_table.py|38b74d272102|422361f2e274",
    "MG-01|mixins/ddl_table.py|38b74d272102|6522578e8c65",
    "MG-01|mixins/ddl_table.py|38b74d272102|9f2f66cd436a",
    "MG-01|mixins/ddl_table.py|38b74d272102|e13e9cebbdb2",
    "MG-01|mixins/ddl_table.py|38b74d272102|fed49783df87",
    "MG-01|mixins/ddl_table_engine.py|c2cff755ee2c|075ab22c2bc7",
    "MG-01|mixins/ddl_table_modifier.py|a4dff3b4bfd7|412f6f51ccc5",
    "MG-01|mixins/ddl_table_statement.py|75ee6018858f|075ab22c2bc7",
    "MG-01|mixins/ddl_table_statement.py|75ee6018858f|fed49783df87",
    "MG-01|mixins/ddl_trigger.py|35ed91c99d0c|72f4ff4a9bd8",
    "MG-01|mixins/ddl_type.py|a4b4d57a3b1a|02b2d5031ea5",
    "MG-01|mixins/ddl_type.py|a4b4d57a3b1a|412f6f51ccc5",
    "MG-01|mixins/ddl_type.py|a4b4d57a3b1a|e13e9cebbdb2",
    "MG-01|mixins/ddl_view.py|890dfbac09a1|02b2d5031ea5",
    "MG-01|mixins/ddl_view.py|890dfbac09a1|3fe79cb26f54",
    "MG-01|mixins/ddl_view.py|890dfbac09a1|6522578e8c65",
    "MG-01|mixins/ddl_view.py|890dfbac09a1|72f4ff4a9bd8",
    "MG-01|mixins/ddl_view.py|890dfbac09a1|9f2f66cd436a",
    "MG-01|mixins/ddl_view.py|890dfbac09a1|e13e9cebbdb2",
    "MG-01|mixins/ddl_view.py|890dfbac09a1|fed49783df87",
    "MG-01|mixins/dml.py|88079130aa68|02b2d5031ea5",
    "MG-01|mixins/dml.py|88079130aa68|075ab22c2bc7",
    "MG-01|mixins/dml.py|88079130aa68|412f6f51ccc5",
    "MG-01|mixins/dml.py|88079130aa68|422361f2e274",
    "MG-01|mixins/dml.py|88079130aa68|6522578e8c65",
    "MG-01|mixins/dml.py|88079130aa68|72f4ff4a9bd8",
    "MG-01|mixins/dml.py|88079130aa68|e13e9cebbdb2",
    "MG-01|mixins/dml.py|88079130aa68|fed49783df87",
    "MG-01|mixins/dml/advisory_lock.py|77fa8e7d6a7d|9f2f66cd436a",
    "MG-01|mixins/dml/copy.py|c78ef49e857c|9f2f66cd436a",
    "MG-01|mixins/dml/extended_statistics.py|b00a0316a185|9f2f66cd436a",
    "MG-01|mixins/dml/locking.py|b40b9f7348b1|9f2f66cd436a",
    "MG-01|mixins/dml/stored_procedure.py|ffbd6403ddeb|9f2f66cd436a",
    "MG-01|mixins/dml/vacuum.py|61e7b685ecf4|9f2f66cd436a",
    "MG-01|mixins/domain.py|e6f377decb42|422361f2e274",
    "MG-01|mixins/dql.py|71d969e2606d|075ab22c2bc7",
    "MG-01|mixins/dql.py|71d969e2606d|3fe79cb26f54",
    "MG-01|mixins/dql.py|71d969e2606d|412f6f51ccc5",
    "MG-01|mixins/dql.py|71d969e2606d|422361f2e274",
    "MG-01|mixins/dql.py|71d969e2606d|6522578e8c65",
    "MG-01|mixins/dql.py|71d969e2606d|9f2f66cd436a",
    "MG-01|mixins/dql.py|71d969e2606d|e13e9cebbdb2",
    "MG-01|mixins/dql.py|71d969e2606d|fed49783df87",
    "MG-01|mixins/exception.py|a8ae7814e8cb|422361f2e274",
    "MG-01|mixins/explain.py|c25033c036f4|02b2d5031ea5",
    "MG-01|mixins/explain.py|c25033c036f4|075ab22c2bc7",
    "MG-01|mixins/explain.py|c25033c036f4|3fe79cb26f54",
    "MG-01|mixins/explain.py|c25033c036f4|422361f2e274",
    "MG-01|mixins/explain.py|c25033c036f4|6522578e8c65",
    "MG-01|mixins/explain.py|c25033c036f4|72f4ff4a9bd8",
    "MG-01|mixins/explain.py|c25033c036f4|9f2f66cd436a",
    "MG-01|mixins/explain.py|c25033c036f4|e13e9cebbdb2",
    "MG-01|mixins/explain.py|c25033c036f4|fed49783df87",
    "MG-01|mixins/expression.py|2305bc362aae|02b2d5031ea5",
    "MG-01|mixins/expression.py|2305bc362aae|422361f2e274",
    "MG-01|mixins/expression.py|2305bc362aae|9f2f66cd436a",
    "MG-01|mixins/extended_property.py|5c07d224af49|e13e9cebbdb2",
    "MG-01|mixins/extension.py|44b62119f8c3|9f2f66cd436a",
    "MG-01|mixins/extensions/address_standardizer.py|3c8c9ddfe722|9f2f66cd436a",
    "MG-01|mixins/extensions/amcheck.py|1505b30b1c59|9f2f66cd436a",
    "MG-01|mixins/extensions/bloom.py|c09cfee54d7c|9f2f66cd436a",
    "MG-01|mixins/extensions/btree_gin.py|2b5f8566c7ef|9f2f66cd436a",
    "MG-01|mixins/extensions/btree_gist.py|8139a7f40175|9f2f66cd436a",
    "MG-01|mixins/extensions/citext.py|a2dfc375dc31|9f2f66cd436a",
    "MG-01|mixins/extensions/cube.py|6e19d36ebb2e|9f2f66cd436a",
    "MG-01|mixins/extensions/earthdistance.py|a13e7dafae42|9f2f66cd436a",
    "MG-01|mixins/extensions/fuzzystrmatch.py|a716f7476548|9f2f66cd436a",
    "MG-01|mixins/extensions/hstore.py|0262ac0a3243|9f2f66cd436a",
    "MG-01|mixins/extensions/hypopg.py|e0b205341a8d|9f2f66cd436a",
    "MG-01|mixins/extensions/intarray.py|868ff9488eca|9f2f66cd436a",
    "MG-01|mixins/extensions/ltree.py|f0f2193da84b|9f2f66cd436a",
    "MG-01|mixins/extensions/orafce.py|6644243502b9|9f2f66cd436a",
    "MG-01|mixins/extensions/pageinspect.py|dd7efcdc1bf7|9f2f66cd436a",
    "MG-01|mixins/extensions/pg_cron.py|d4e0f2ca637d|9f2f66cd436a",
    "MG-01|mixins/extensions/pg_hint_plan.py|9467b22ba7ab|9f2f66cd436a",
    "MG-01|mixins/extensions/pg_jsonschema.py|4f69fa85bb80|9f2f66cd436a",
    "MG-01|mixins/extensions/pg_logicalinspect.py|9d6ac3368353|9f2f66cd436a",
    "MG-01|mixins/extensions/pg_partman.py|be4048c2fdf2|9f2f66cd436a",
    "MG-01|mixins/extensions/pg_repack.py|8030f414eaa9|9f2f66cd436a",
    "MG-01|mixins/extensions/pg_stat_statements.py|ff76795ea914|9f2f66cd436a",
    "MG-01|mixins/extensions/pg_surgery.py|f3f302be2775|9f2f66cd436a",
    "MG-01|mixins/extensions/pg_trgm.py|3cfb417e349f|9f2f66cd436a",
    "MG-01|mixins/extensions/pg_walinspect.py|609eafa5d517|9f2f66cd436a",
    "MG-01|mixins/extensions/pgaudit.py|196586bbd5a7|9f2f66cd436a",
    "MG-01|mixins/extensions/pgcrypto.py|5cd1a05dcd3f|9f2f66cd436a",
    "MG-01|mixins/extensions/pglogical.py|fd8c26c951bd|9f2f66cd436a",
    "MG-01|mixins/extensions/pgroonga.py|fda7661297a0|9f2f66cd436a",
    "MG-01|mixins/extensions/pgrouting.py|87505623b7d8|9f2f66cd436a",
    "MG-01|mixins/extensions/pgstattuple.py|47b2569e9c7b|9f2f66cd436a",
    "MG-01|mixins/extensions/pgvector.py|cdd5b5d1575a|9f2f66cd436a",
    "MG-01|mixins/extensions/postgis.py|56b4c541d3d8|9f2f66cd436a",
    "MG-01|mixins/extensions/postgis_raster.py|f719e2e2696f|9f2f66cd436a",
    "MG-01|mixins/extensions/tablefunc.py|85c9a1193e21|9f2f66cd436a",
    "MG-01|mixins/extensions/timescaledb.py|00943b3e0279|9f2f66cd436a",
    "MG-01|mixins/extensions/unaccent.py|9b4a3a0244d3|9f2f66cd436a",
    "MG-01|mixins/extensions/uuid_ossp.py|6533f3a46b8b|9f2f66cd436a",
    "MG-01|mixins/external_function.py|034a3fc78cc6|422361f2e274",
    "MG-01|mixins/features.py|0fce9a36587d|02b2d5031ea5",
    "MG-01|mixins/features.py|0fce9a36587d|9f2f66cd436a",
    "MG-01|mixins/file_format.py|63cb1ba81f1d|412f6f51ccc5",
    "MG-01|mixins/filter_clause.py|bf1ad4d5036d|422361f2e274",
    "MG-01|mixins/filter_clause.py|bf1ad4d5036d|6522578e8c65",
    "MG-01|mixins/filter_clause.py|bf1ad4d5036d|9f2f66cd436a",
    "MG-01|mixins/flashback.py|97ca11208cdd|02b2d5031ea5",
    "MG-01|mixins/fts5.py|c0f02fa05985|72f4ff4a9bd8",
    "MG-01|mixins/fulltext.py|8196b96525e8|075ab22c2bc7",
    "MG-01|mixins/fulltext.py|8196b96525e8|fed49783df87",
    "MG-01|mixins/fulltext_search.py|bfaed79e677f|6522578e8c65",
    "MG-01|mixins/function.py|e97cd9f2f5b1|075ab22c2bc7",
    "MG-01|mixins/function.py|e97cd9f2f5b1|422361f2e274",
    "MG-01|mixins/function.py|e97cd9f2f5b1|6522578e8c65",
    "MG-01|mixins/function.py|e97cd9f2f5b1|72f4ff4a9bd8",
    "MG-01|mixins/function.py|e97cd9f2f5b1|9f2f66cd436a",
    "MG-01|mixins/function.py|e97cd9f2f5b1|fed49783df87",
    "MG-01|mixins/functions.py|90002bc8fe71|02b2d5031ea5",
    "MG-01|mixins/generated_column.py|78fa7d748a93|3fe79cb26f54",
    "MG-01|mixins/generated_column.py|78fa7d748a93|412f6f51ccc5",
    "MG-01|mixins/generated_column.py|78fa7d748a93|422361f2e274",
    "MG-01|mixins/generated_column.py|78fa7d748a93|6522578e8c65",
    "MG-01|mixins/generated_column.py|78fa7d748a93|9f2f66cd436a",
    "MG-01|mixins/generated_column.py|78fa7d748a93|e13e9cebbdb2",
    "MG-01|mixins/generated_column.py|78fa7d748a93|fed49783df87",
    "MG-01|mixins/geopoly.py|f9eec4c5604e|72f4ff4a9bd8",
    "MG-01|mixins/graph.py|a1537a7ee26b|422361f2e274",
    "MG-01|mixins/graph.py|a1537a7ee26b|e13e9cebbdb2",
    "MG-01|mixins/grouping.py|22d9682049f8|075ab22c2bc7",
    "MG-01|mixins/grouping.py|22d9682049f8|422361f2e274",
    "MG-01|mixins/grouping.py|22d9682049f8|6522578e8c65",
    "MG-01|mixins/grouping.py|22d9682049f8|9f2f66cd436a",
    "MG-01|mixins/grouping.py|22d9682049f8|e13e9cebbdb2",
    "MG-01|mixins/grouping.py|22d9682049f8|fed49783df87",
    "MG-01|mixins/hierarchical.py|e4e4f84975de|02b2d5031ea5",
    "MG-01|mixins/hint.py|fac17656a61f|02b2d5031ea5",
    "MG-01|mixins/identifier.py|81fda1b62450|422361f2e274",
    "MG-01|mixins/identifier.py|81fda1b62450|e13e9cebbdb2",
    "MG-01|mixins/identity_column.py|0b839706f72e|3fe79cb26f54",
    "MG-01|mixins/identity_column.py|0b839706f72e|422361f2e274",
    "MG-01|mixins/identity_column.py|0b839706f72e|9f2f66cd436a",
    "MG-01|mixins/identity_column.py|0b839706f72e|e13e9cebbdb2",
    "MG-01|mixins/ilike.py|19dc57e137bd|14c5b79e0ace",
    "MG-01|mixins/ilike.py|19dc57e137bd|412f6f51ccc5",
    "MG-01|mixins/ilike.py|19dc57e137bd|9f2f66cd436a",
    "MG-01|mixins/index.py|84bfd0be7524|02b2d5031ea5",
    "MG-01|mixins/index.py|84bfd0be7524|075ab22c2bc7",
    "MG-01|mixins/index.py|84bfd0be7524|3fe79cb26f54",
    "MG-01|mixins/index.py|84bfd0be7524|412f6f51ccc5",
    "MG-01|mixins/index.py|84bfd0be7524|e13e9cebbdb2",
    "MG-01|mixins/introspection.py|4f2655e16ce6|02b2d5031ea5",
    "MG-01|mixins/introspection.py|4f2655e16ce6|075ab22c2bc7",
    "MG-01|mixins/introspection.py|4f2655e16ce6|3fe79cb26f54",
    "MG-01|mixins/introspection.py|4f2655e16ce6|412f6f51ccc5",
    "MG-01|mixins/introspection.py|4f2655e16ce6|422361f2e274",
    "MG-01|mixins/introspection.py|4f2655e16ce6|6522578e8c65",
    "MG-01|mixins/introspection.py|4f2655e16ce6|72f4ff4a9bd8",
    "MG-01|mixins/introspection.py|4f2655e16ce6|9f2f66cd436a",
    "MG-01|mixins/introspection.py|4f2655e16ce6|e13e9cebbdb2",
    "MG-01|mixins/introspection.py|4f2655e16ce6|fed49783df87",
    "MG-01|mixins/join.py|35c67bdf4f91|075ab22c2bc7",
    "MG-01|mixins/join.py|35c67bdf4f91|6522578e8c65",
    "MG-01|mixins/join.py|35c67bdf4f91|9f2f66cd436a",
    "MG-01|mixins/join.py|35c67bdf4f91|fed49783df87",
    "MG-01|mixins/json.py|bc1efff65f16|02b2d5031ea5",
    "MG-01|mixins/json.py|bc1efff65f16|075ab22c2bc7",
    "MG-01|mixins/json.py|bc1efff65f16|3fe79cb26f54",
    "MG-01|mixins/json.py|bc1efff65f16|422361f2e274",
    "MG-01|mixins/json.py|bc1efff65f16|6522578e8c65",
    "MG-01|mixins/json.py|bc1efff65f16|9f2f66cd436a",
    "MG-01|mixins/json.py|bc1efff65f16|e13e9cebbdb2",
    "MG-01|mixins/json.py|bc1efff65f16|fed49783df87",
    "MG-01|mixins/json_duality_view.py|80cc1bdb2c13|075ab22c2bc7",
    "MG-01|mixins/json_duality_view.py|80cc1bdb2c13|fed49783df87",
    "MG-01|mixins/lateral.py|76a1a5a59b35|e13e9cebbdb2",
    "MG-01|mixins/lateral_join.py|f7991ce9dd11|9f2f66cd436a",
    "MG-01|mixins/literal.py|42e4395171e6|02b2d5031ea5",
    "MG-01|mixins/literal.py|42e4395171e6|075ab22c2bc7",
    "MG-01|mixins/literal.py|42e4395171e6|3fe79cb26f54",
    "MG-01|mixins/literal.py|42e4395171e6|412f6f51ccc5",
    "MG-01|mixins/literal.py|42e4395171e6|422361f2e274",
    "MG-01|mixins/literal.py|42e4395171e6|6522578e8c65",
    "MG-01|mixins/literal.py|42e4395171e6|72f4ff4a9bd8",
    "MG-01|mixins/literal.py|42e4395171e6|9f2f66cd436a",
    "MG-01|mixins/literal.py|42e4395171e6|e13e9cebbdb2",
    "MG-01|mixins/literal.py|42e4395171e6|fed49783df87",
    "MG-01|mixins/load_xml.py|4a8d79e769dd|075ab22c2bc7",
    "MG-01|mixins/load_xml.py|4a8d79e769dd|fed49783df87",
    "MG-01|mixins/locking.py|b40b9f7348b1|02b2d5031ea5",
    "MG-01|mixins/locking.py|b40b9f7348b1|075ab22c2bc7",
    "MG-01|mixins/locking.py|b40b9f7348b1|422361f2e274",
    "MG-01|mixins/locking.py|b40b9f7348b1|6522578e8c65",
    "MG-01|mixins/locking.py|b40b9f7348b1|e13e9cebbdb2",
    "MG-01|mixins/locking.py|b40b9f7348b1|fed49783df87",
    "MG-01|mixins/logical_replication.py|50bb4b395209|9f2f66cd436a",
    "MG-01|mixins/maintenance.py|c95ae3a04655|075ab22c2bc7",
    "MG-01|mixins/maintenance.py|c95ae3a04655|72f4ff4a9bd8",
    "MG-01|mixins/maintenance.py|c95ae3a04655|fed49783df87",
    "MG-01|mixins/materialized_view.py|850956ad8dcf|02b2d5031ea5",
    "MG-01|mixins/materialized_view.py|850956ad8dcf|075ab22c2bc7",
    "MG-01|mixins/materialized_view.py|850956ad8dcf|3fe79cb26f54",
    "MG-01|mixins/materialized_view.py|850956ad8dcf|412f6f51ccc5",
    "MG-01|mixins/materialized_view.py|850956ad8dcf|9f2f66cd436a",
    "MG-01|mixins/memory_optimized.py|139515f6b74a|e13e9cebbdb2",
    "MG-01|mixins/merge.py|bdf816b9fc1e|3fe79cb26f54",
    "MG-01|mixins/merge.py|bdf816b9fc1e|9f2f66cd436a",
    "MG-01|mixins/merge.py|bdf816b9fc1e|e13e9cebbdb2",
    "MG-01|mixins/namespace.py|c22184a4f4ef|02b2d5031ea5",
    "MG-01|mixins/namespace.py|c22184a4f4ef|075ab22c2bc7",
    "MG-01|mixins/namespace.py|c22184a4f4ef|3fe79cb26f54",
    "MG-01|mixins/namespace.py|c22184a4f4ef|412f6f51ccc5",
    "MG-01|mixins/namespace.py|c22184a4f4ef|422361f2e274",
    "MG-01|mixins/namespace.py|c22184a4f4ef|6522578e8c65",
    "MG-01|mixins/namespace.py|c22184a4f4ef|9f2f66cd436a",
    "MG-01|mixins/namespace.py|c22184a4f4ef|e13e9cebbdb2",
    "MG-01|mixins/namespace.py|c22184a4f4ef|fed49783df87",
    "MG-01|mixins/optimizer_hint.py|da8e2ee61c0d|02b2d5031ea5",
    "MG-01|mixins/optimizer_hint.py|da8e2ee61c0d|075ab22c2bc7",
    "MG-01|mixins/optimizer_hint.py|da8e2ee61c0d|fed49783df87",
    "MG-01|mixins/ordered_set_aggregation.py|ff41c90d11ca|412f6f51ccc5",
    "MG-01|mixins/ordered_set_aggregation.py|ff41c90d11ca|422361f2e274",
    "MG-01|mixins/ordered_set_aggregation.py|ff41c90d11ca|9f2f66cd436a",
    "MG-01|mixins/package.py|0d44caa53f26|422361f2e274",
    "MG-01|mixins/pagination.py|801bd530e076|02b2d5031ea5",
    "MG-01|mixins/parallel_query.py|2d41d3cff8fa|9f2f66cd436a",
    "MG-01|mixins/partition.py|04800b770eb4|02b2d5031ea5",
    "MG-01|mixins/partition.py|04800b770eb4|075ab22c2bc7",
    "MG-01|mixins/partition.py|04800b770eb4|3fe79cb26f54",
    "MG-01|mixins/partition.py|04800b770eb4|412f6f51ccc5",
    "MG-01|mixins/partition.py|04800b770eb4|422361f2e274",
    "MG-01|mixins/partition.py|04800b770eb4|6522578e8c65",
    "MG-01|mixins/partition.py|04800b770eb4|e13e9cebbdb2",
    "MG-01|mixins/partition.py|04800b770eb4|fed49783df87",
    "MG-01|mixins/pipe.py|4d045a8d3422|412f6f51ccc5",
    "MG-01|mixins/pivot.py|2ed9074e1f42|02b2d5031ea5",
    "MG-01|mixins/pivot.py|2ed9074e1f42|412f6f51ccc5",
    "MG-01|mixins/pivot.py|2ed9074e1f42|e13e9cebbdb2",
    "MG-01|mixins/predicate.py|7b38b3dc295a|3fe79cb26f54",
    "MG-01|mixins/property_graph_query.py|ee5116e4ea44|9f2f66cd436a",
    "MG-01|mixins/protocol_support.py|f5df8055f5f9|e13e9cebbdb2",
    "MG-01|mixins/qualify_clause.py|92aeda208604|075ab22c2bc7",
    "MG-01|mixins/qualify_clause.py|92aeda208604|3fe79cb26f54",
    "MG-01|mixins/qualify_clause.py|92aeda208604|422361f2e274",
    "MG-01|mixins/query_optimization.py|1dd85523cf40|9f2f66cd436a",
    "MG-01|mixins/reindex.py|ddbc45b42b69|72f4ff4a9bd8",
    "MG-01|mixins/returning.py|8e2ee78142f3|075ab22c2bc7",
    "MG-01|mixins/returning.py|8e2ee78142f3|422361f2e274",
    "MG-01|mixins/returning.py|8e2ee78142f3|6522578e8c65",
    "MG-01|mixins/returning.py|8e2ee78142f3|9f2f66cd436a",
    "MG-01|mixins/returning.py|8e2ee78142f3|e13e9cebbdb2",
    "MG-01|mixins/role.py|4a09dd764734|422361f2e274",
    "MG-01|mixins/routine.py|6e639cd96fda|02b2d5031ea5",
    "MG-01|mixins/routine.py|6e639cd96fda|075ab22c2bc7",
    "MG-01|mixins/routine.py|6e639cd96fda|412f6f51ccc5",
    "MG-01|mixins/routine.py|6e639cd96fda|422361f2e274",
    "MG-01|mixins/routine.py|6e639cd96fda|e13e9cebbdb2",
    "MG-01|mixins/routine.py|6e639cd96fda|fed49783df87",
    "MG-01|mixins/rtree.py|3a0e35ece591|72f4ff4a9bd8",
    "MG-01|mixins/sample.py|ebee0fb3f9fb|412f6f51ccc5",
    "MG-01|mixins/schema.py|3cc0959771b0|02b2d5031ea5",
    "MG-01|mixins/schema.py|3cc0959771b0|3fe79cb26f54",
    "MG-01|mixins/schema.py|3cc0959771b0|412f6f51ccc5",
    "MG-01|mixins/schema.py|3cc0959771b0|6522578e8c65",
    "MG-01|mixins/schema.py|3cc0959771b0|9f2f66cd436a",
    "MG-01|mixins/schema.py|3cc0959771b0|e13e9cebbdb2",
    "MG-01|mixins/schema.py|3cc0959771b0|fed49783df87",
    "MG-01|mixins/sequence.py|04d4fe72608a|02b2d5031ea5",
    "MG-01|mixins/sequence.py|04d4fe72608a|075ab22c2bc7",
    "MG-01|mixins/sequence.py|04d4fe72608a|412f6f51ccc5",
    "MG-01|mixins/sequence.py|04d4fe72608a|422361f2e274",
    "MG-01|mixins/sequence.py|04d4fe72608a|6522578e8c65",
    "MG-01|mixins/sequence.py|04d4fe72608a|9f2f66cd436a",
    "MG-01|mixins/sequence.py|04d4fe72608a|e13e9cebbdb2",
    "MG-01|mixins/set_operation.py|24c4b4e03cae|02b2d5031ea5",
    "MG-01|mixins/set_operation.py|24c4b4e03cae|075ab22c2bc7",
    "MG-01|mixins/set_operation.py|24c4b4e03cae|3fe79cb26f54",
    "MG-01|mixins/set_operation.py|24c4b4e03cae|412f6f51ccc5",
    "MG-01|mixins/set_operation.py|24c4b4e03cae|6522578e8c65",
    "MG-01|mixins/set_operation.py|24c4b4e03cae|9f2f66cd436a",
    "MG-01|mixins/set_operation.py|24c4b4e03cae|e13e9cebbdb2",
    "MG-01|mixins/set_operation.py|24c4b4e03cae|fed49783df87",
    "MG-01|mixins/set_type.py|f91ad7a604c3|075ab22c2bc7",
    "MG-01|mixins/set_type.py|f91ad7a604c3|6522578e8c65",
    "MG-01|mixins/set_type.py|f91ad7a604c3|fed49783df87",
    "MG-01|mixins/show.py|72830693bf29|412f6f51ccc5",
    "MG-01|mixins/show.py|72830693bf29|9f2f66cd436a",
    "MG-01|mixins/spatial.py|6f7dc554247d|02b2d5031ea5",
    "MG-01|mixins/spatial.py|6f7dc554247d|075ab22c2bc7",
    "MG-01|mixins/spatial.py|6f7dc554247d|6522578e8c65",
    "MG-01|mixins/spatial.py|6f7dc554247d|fed49783df87",
    "MG-01|mixins/stage.py|ea032a302173|412f6f51ccc5",
    "MG-01|mixins/status.py|4382502cd785|075ab22c2bc7",
    "MG-01|mixins/status.py|4382502cd785|6522578e8c65",
    "MG-01|mixins/stream.py|f55b90ebb1cc|412f6f51ccc5",
    "MG-01|mixins/synonym.py|7bbb86cb8457|02b2d5031ea5",
    "MG-01|mixins/system_versioning.py|71615ae3bf2f|6522578e8c65",
    "MG-01|mixins/table_options.py|fee5dd28efb2|3fe79cb26f54",
    "MG-01|mixins/task.py|ee5636dfcccc|412f6f51ccc5",
    "MG-01|mixins/temporal.py|4e2a6f0600d9|e13e9cebbdb2",
    "MG-01|mixins/time_travel.py|a68465f98fdf|412f6f51ccc5",
    "MG-01|mixins/transaction.py|6808e49a9cc7|02b2d5031ea5",
    "MG-01|mixins/transaction.py|6808e49a9cc7|075ab22c2bc7",
    "MG-01|mixins/transaction.py|6808e49a9cc7|3fe79cb26f54",
    "MG-01|mixins/transaction.py|6808e49a9cc7|412f6f51ccc5",
    "MG-01|mixins/transaction.py|6808e49a9cc7|422361f2e274",
    "MG-01|mixins/transaction.py|6808e49a9cc7|6522578e8c65",
    "MG-01|mixins/transaction.py|6808e49a9cc7|72f4ff4a9bd8",
    "MG-01|mixins/transaction.py|6808e49a9cc7|9f2f66cd436a",
    "MG-01|mixins/transaction.py|6808e49a9cc7|e13e9cebbdb2",
    "MG-01|mixins/transaction.py|6808e49a9cc7|fed49783df87",
    "MG-01|mixins/transactional_d_d_l.py|9303d47a5000|14c5b79e0ace",
    "MG-01|mixins/transactional_d_d_l.py|9303d47a5000|72f4ff4a9bd8",
    "MG-01|mixins/trigger.py|bcc0948210c1|02b2d5031ea5",
    "MG-01|mixins/trigger.py|bcc0948210c1|075ab22c2bc7",
    "MG-01|mixins/trigger.py|bcc0948210c1|6522578e8c65",
    "MG-01|mixins/trigger.py|bcc0948210c1|e13e9cebbdb2",
    "MG-01|mixins/trigger.py|bcc0948210c1|fed49783df87",
    "MG-01|mixins/trim.py|dece41753aad|075ab22c2bc7",
    "MG-01|mixins/trim.py|dece41753aad|3fe79cb26f54",
    "MG-01|mixins/trim.py|dece41753aad|412f6f51ccc5",
    "MG-01|mixins/trim.py|dece41753aad|e13e9cebbdb2",
    "MG-01|mixins/truncate.py|9b51168b8bc2|02b2d5031ea5",
    "MG-01|mixins/truncate.py|9b51168b8bc2|075ab22c2bc7",
    "MG-01|mixins/truncate.py|9b51168b8bc2|3fe79cb26f54",
    "MG-01|mixins/truncate.py|9b51168b8bc2|412f6f51ccc5",
    "MG-01|mixins/truncate.py|9b51168b8bc2|422361f2e274",
    "MG-01|mixins/truncate.py|9b51168b8bc2|6522578e8c65",
    "MG-01|mixins/truncate.py|9b51168b8bc2|9f2f66cd436a",
    "MG-01|mixins/truncate.py|9b51168b8bc2|fed49783df87",
    "MG-01|mixins/types.py|3180f1bd8118|02b2d5031ea5",
    "MG-01|mixins/types.py|3180f1bd8118|075ab22c2bc7",
    "MG-01|mixins/types.py|3180f1bd8118|422361f2e274",
    "MG-01|mixins/types.py|3180f1bd8118|6522578e8c65",
    "MG-01|mixins/types.py|3180f1bd8118|72f4ff4a9bd8",
    "MG-01|mixins/types.py|3180f1bd8118|e13e9cebbdb2",
    "MG-01|mixins/types.py|3180f1bd8118|fed49783df87",
    "MG-01|mixins/types/array_enhanced.py|53878b7cb6a4|9f2f66cd436a",
    "MG-01|mixins/types/data_type.py|6be539a7c3db|9f2f66cd436a",
    "MG-01|mixins/types/data_type_formatting.py|a06c095bfe67|9f2f66cd436a",
    "MG-01|mixins/types/enum.py|0cf5bf35aa9a|9f2f66cd436a",
    "MG-01|mixins/types/full_text_search.py|648aa695184c|9f2f66cd436a",
    "MG-01|mixins/types/jsonb_enhanced.py|651056ed3f4b|9f2f66cd436a",
    "MG-01|mixins/types/multirange.py|a671bbf1bc6f|9f2f66cd436a",
    "MG-01|mixins/types/range_type.py|a9b2caaa0475|9f2f66cd436a",
    "MG-01|mixins/undrop.py|feba11a14dbf|412f6f51ccc5",
    "MG-01|mixins/upsert.py|fd6c96f9399e|075ab22c2bc7",
    "MG-01|mixins/upsert.py|fd6c96f9399e|3fe79cb26f54",
    "MG-01|mixins/upsert.py|fd6c96f9399e|422361f2e274",
    "MG-01|mixins/upsert.py|fd6c96f9399e|6522578e8c65",
    "MG-01|mixins/upsert.py|fd6c96f9399e|9f2f66cd436a",
    "MG-01|mixins/upsert.py|fd6c96f9399e|e13e9cebbdb2",
    "MG-01|mixins/user.py|9dafd26228e3|422361f2e274",
    "MG-01|mixins/uuid.py|137ba7eba616|9f2f66cd436a",
    "MG-01|mixins/uuid.py|137ba7eba616|e13e9cebbdb2",
    "MG-01|mixins/variant.py|6b037dd33522|412f6f51ccc5",
    "MG-01|mixins/vector.py|00fd42788a16|02b2d5031ea5",
    "MG-01|mixins/vector.py|00fd42788a16|fed49783df87",
    "MG-01|mixins/view.py|64676217ea85|075ab22c2bc7",
    "MG-01|mixins/virtual_table.py|e2d065ef4d39|72f4ff4a9bd8",
    "MG-01|mixins/warehouse.py|dcd5e1d3e5a9|412f6f51ccc5",
    "MG-01|mixins/wildcard.py|80805d9362b5|075ab22c2bc7",
    "MG-01|mixins/wildcard.py|80805d9362b5|412f6f51ccc5",
    "MG-01|mixins/window.py|025de9de2e20|075ab22c2bc7",
    "MG-01|mixins/window.py|025de9de2e20|3fe79cb26f54",
    "MG-01|mixins/window.py|025de9de2e20|6522578e8c65",
    "MG-01|mixins/window.py|025de9de2e20|9f2f66cd436a",
    "MG-01|mixins/window.py|025de9de2e20|e13e9cebbdb2",
    "MG-01|mixins/window.py|025de9de2e20|fed49783df87",
    "MG-01|mixins/xml.py|cdef34f4da95|9f2f66cd436a",
    "MG-01|show/dialect.py|f417a0dac15a|02b2d5031ea5",
    "MG-01|show/dialect.py|f417a0dac15a|075ab22c2bc7",
    "MG-01|show/dialect.py|f417a0dac15a|6522578e8c65",
    "MG-01|show/dialect.py|f417a0dac15a|fed49783df87",
    "MG-01|transaction.py|6808e49a9cc7|6522578e8c65",
    "MG-02|mixins/maintenance.py|1aa75dbc5a77|fed49783df87",
    "MG-02|mixins/maintenance.py|324dfc0756d9|fed49783df87",
    "MG-02|mixins/maintenance.py|55af54007e02|fed49783df87",
    "MG-02|mixins/maintenance.py|a8ac69132e12|fed49783df87",
    "MG-02|mixins/maintenance.py|fbc5f0ad3fb8|fed49783df87",
    "MG-02|mixins/routine.py|c4efb8135b2c|e13e9cebbdb2",
    "MG-06|mixins/collation.py|e468f5f881e0|9f2f66cd436a",
    "MG-06|mixins/data_type.py|c40389e302bb|3fe79cb26f54",
    "MG-06|mixins/data_type.py|f639601d903f|9f2f66cd436a",
    "MG-06|mixins/ddl/collation.py|e468f5f881e0|9f2f66cd436a",
    "MG-06|mixins/ddl/routine.py|955ee28ef463|9f2f66cd436a",
    "MG-06|mixins/grouping.py|75da37400139|9f2f66cd436a",
    "MG-06|mixins/join.py|cc65c08bff56|075ab22c2bc7",
    "MG-06|mixins/query_optimization.py|af831fd9c01d|9f2f66cd436a",
    "MG-06|mixins/transaction.py|5133399ac66d|6522578e8c65",
    "MG-06|mixins/types/data_type.py|f639601d903f|9f2f66cd436a",
    "MG-06|mixins/virtual_table.py|3572629b06d8|72f4ff4a9bd8",
    "MG-06|mixins/virtual_table.py|7ab70241c450|72f4ff4a9bd8",
    "MG-06|mixins/virtual_table.py|c39ac7163e41|72f4ff4a9bd8",
    "MG-06|transaction.py|5133399ac66d|6522578e8c65",
    "MG-10|dialect/mixins/function_call.py|ae6d68591911|54bc3970d37e",
    "MG-10|mixins/maintenance.py|4eaedd0d16ab|fed49783df87",
    "MG-10|mixins/maintenance.py|757c3aeb7bb9|fed49783df87",
    "MG-10|mixins/maintenance.py|79cc2828f80f|fed49783df87",
    "MG-10|mixins/maintenance.py|acb7bbe8066f|fed49783df87",
    "MG-10|mixins/maintenance.py|d8d6c58b2212|fed49783df87",
    # GRP-10: pre-existing generic aggregate classes, unrelated to the
    # partition family. Partition classes carry no GRP-10 entries.
    "GRP-10|dialect/mixins/expression.py|2a6a131ddf9a|54bc3970d37e",
    "GRP-10|dialect/mixins/expression.py|7191d6196cf3|54bc3970d37e",
    "GRP-10|dialect/mixins/expression.py|9c38519e891d|54bc3970d37e",
    "GRP-10|dialect/mixins/expression.py|df405ff0bde1|54bc3970d37e",
    "GRP-10|dialect/mixins/introspection.py|2aa6dff76f49|54bc3970d37e",
    "GRP-10|dialect/mixins/introspection.py|4e973b21a70b|54bc3970d37e",
    "GRP-10|dialect/mixins/introspection.py|a6d72710956e|54bc3970d37e",
    "GRP-10|dialect/mixins/introspection.py|dc8aef33d8f5|54bc3970d37e",
    "GRP-10|dialect/mixins/introspection.py|ea9b357fd6ed|54bc3970d37e",
    "GRP-10|dialect/mixins/object_database_name.py|fd91b085d8ed|54bc3970d37e",
    "GRP-10|dialect/mixins/object_domain_name.py|e5bd5f95ff1a|54bc3970d37e",
    "GRP-10|dialect/mixins/object_foreign_table_name.py|302f113b6cff|54bc3970d37e",
    "GRP-10|dialect/mixins/object_function_name.py|74c31171bf17|54bc3970d37e",
    "GRP-10|dialect/mixins/object_index_name.py|ae2fe5166375|54bc3970d37e",
    "GRP-10|dialect/mixins/object_materialized_view_name.py|fb1836646131|54bc3970d37e",
    "GRP-10|dialect/mixins/object_procedure_name.py|5a0bd8d2adfe|54bc3970d37e",
    "GRP-10|dialect/mixins/object_property_graph_name.py|e82270e01daa|54bc3970d37e",
    "GRP-10|dialect/mixins/object_schema_name.py|f61411e934f2|54bc3970d37e",
    "GRP-10|dialect/mixins/object_sequence_name.py|e24dfcc14d28|54bc3970d37e",
    "GRP-10|dialect/mixins/object_synonym_name.py|6c77d8e6379b|54bc3970d37e",
    "GRP-10|dialect/mixins/object_table_name.py|d2d22760833d|54bc3970d37e",
    "GRP-10|dialect/mixins/object_trigger_name.py|74f0cb864e5a|54bc3970d37e",
    "GRP-10|dialect/mixins/object_type_name.py|352d16a6a266|54bc3970d37e",
    "GRP-10|dialect/mixins/object_view_name.py|1e7e88ed47b9|54bc3970d37e",
    "GRP-10|dialect/mixins/returning_mixin.py|2731b502ff62|54bc3970d37e",
    "GRP-10|dialect/mixins/returning_mixin.py|3d45837b6caa|54bc3970d37e",
    "GRP-10|dialect/mixins/returning_mixin.py|660b614eca70|54bc3970d37e",
    "GRP-10|dialect/mixins/returning_mixin.py|bf913484a8c6|54bc3970d37e",
    "GRP-10|dialect/mixins/returning_mixin.py|de34bf63027e|54bc3970d37e",
    "GRP-10|dialect/mixins/returning_mixin.py|faa48cf5b695|54bc3970d37e",
    "GRP-10|dialect/mixins/user_defined_type.py|1ac67e93380b|54bc3970d37e",
    "GRP-10|dialect/protocols/object/index.py|cd412b8dee0c|54bc3970d37e",
    "GRP-10|dialect/protocols/object/relation.py|4ff84656afb7|54bc3970d37e",
    "GRP-10|dialect/protocols/object/relation.py|5e742cc87468|54bc3970d37e",
    "GRP-10|dialect/protocols/object/relation.py|8ef51d84bf50|54bc3970d37e",
    "GRP-10|dialect/protocols/object/relation.py|bb950b99dbd9|54bc3970d37e",
    "GRP-10|dialect/protocols/object/routine.py|15b3a3788949|54bc3970d37e",
    "GRP-10|dialect/protocols/object/sequence.py|054bb32ec1d3|54bc3970d37e",
    "GRP-10|dialect/protocols/object/synonym.py|75685b45e4c2|54bc3970d37e",
    "GRP-10|dialect/protocols/object/trigger.py|1a7545920f69|54bc3970d37e",
    "GRP-10|dialect/protocols/object/type_.py|7b087c58b744|54bc3970d37e",
    "GRP-10|dialect/protocols/query/returning.py|22825add0e13|54bc3970d37e",
    "GRP-10|dialect/protocols/query/returning.py|256df93848fe|54bc3970d37e",
    "GRP-10|dialect/protocols/query/returning.py|a53190433ff7|54bc3970d37e",
    "GRP-10|dialect/protocols/query/returning.py|e8db4bff0a58|54bc3970d37e",
    "GRP-10|dialect/protocols/sqlxml/xml_querying.py|2c8fb6495e17|54bc3970d37e",
    "GRP-10|dialect/protocols/sqlxml/xml_querying.py|57f2f90d6f77|54bc3970d37e",
    "GRP-10|dialect/protocols/sqlxml/xml_querying.py|b39914a6f4d1|54bc3970d37e",
    "GRP-10|dialect/protocols/sqlxml/xml_querying.py|ec67f8d2009e|54bc3970d37e",
    "GRP-10|dialect/protocols/sqlxml/xml_querying.py|f39682a0e9d2|54bc3970d37e",
    # ClickHouse's table-engine capability container is also used as a base by
    # two backend-local rendering mixins; both predate the partition work and
    # are unrelated to it.
    "GRP-10|mixins/ddl_table_engine.py|983b2ddb6869|075ab22c2bc7",
    "GRP-10|mixins/ddl_table_engine.py|f258e73fe13e|075ab22c2bc7",
)


def _subject_digests(subject: ExpressionSubject) -> Set[str]:
    return {_provider_digest(root.module) for root in subject.roots}


def expected_baseline(rule: str, subject: ExpressionSubject) -> Set[str]:
    """The pinned entries for *rule* that belong to this subject."""
    digests = _subject_digests(subject)
    return {
        entry
        for entry in MIGRATION_BASELINE
        if entry.startswith(rule + "|") and entry.rsplit("|", 1)[-1] in digests
    }


def _assert_against_baseline(
    rule: str, findings: Sequence[Finding], subject: ExpressionSubject
) -> None:
    measured = {finding.key: finding for finding in findings}
    expected = expected_baseline(rule, subject)
    new = sorted(set(measured) - expected)
    details: List[str] = []
    if new:
        details.append(
            "{0}: new violations not in the migration baseline:\n".format(rule)
            + "\n".join(measured[key].text for key in new)
        )
    assert not details, "\n\n".join(details)


# ---- the tests every consumer runs -------------------------------------- #


def test_every_capability_group_declares_a_gate_or_container(
    subject: ExpressionSubject,
) -> None:
    """A group decides gated, ungated or container; silence is a finding."""
    _assert_against_baseline("MG-01", gate_classification_offenders(subject), subject)


def test_gate_discovery_is_direct_not_dynamic(subject: ExpressionSubject) -> None:
    """Gate members are written down, never fetched or assembled by name."""
    _assert_against_baseline("MG-02", gate_dispatch_offenders(subject), subject)


def test_gate_switch_and_validator_live_in_the_group(
    subject: ExpressionSubject,
) -> None:
    """One parameterless switch, one validator, both inside the group."""
    _assert_against_baseline("MG-03", gate_switch_offenders(subject), subject)


def test_every_formatter_goes_through_the_gate(subject: ExpressionSubject) -> None:
    """A gated group has no formatter that skips its gate validator."""
    _assert_against_baseline("MG-04", gate_coverage_offenders(subject), subject)


def test_a_container_declares_no_gate(subject: ExpressionSubject) -> None:
    """A container holds members and answers no single capability question."""
    _assert_against_baseline("MG-05", container_gate_offenders(subject), subject)


def test_no_pseudo_gate_outside_the_owning_group(subject: ExpressionSubject) -> None:
    """A gate member belongs to exactly one group, at its own address."""
    _assert_against_baseline("MG-06", pseudo_gate_offenders(subject), subject)


def test_an_override_keeps_the_group_gate(subject: ExpressionSubject) -> None:
    """An override may replace the switch; a redefined validator still reads it."""
    _assert_against_baseline("MG-07", override_gate_offenders(subject), subject)


def test_gate_markers_are_literals(subject: ExpressionSubject) -> None:
    """Classification is declared in the class body, not computed at import."""
    _assert_against_baseline("MG-08", marker_literal_offenders(subject), subject)


def test_group_identity_and_classification_agree(
    subject: ExpressionSubject,
) -> None:
    """A stable address and a single classification per group."""
    _assert_against_baseline("MG-09", group_identity_offenders(subject), subject)


def test_no_shape_test_decides_a_group(subject: ExpressionSubject) -> None:
    """Composition and declaration decide a group, not ``hasattr``/``isinstance``."""
    _assert_against_baseline("MG-10", shape_test_offenders(subject), subject)


# ---- GRP-10: capability classes do not mix groups ------------------------- #
#
# A capability class is one group's declaration. Generic groups are separate
# subsets, so a generic class may not inherit another generic class. A specific
# class either stands alone or realizes exactly one generic subset, and one
# generic subset is realized by at most one specific class. The relation is read
# from source because it is a fact about the declared class hierarchy, not about
# any one backend's runtime behaviour.


class _ClassRecord(NamedTuple):
    module: str
    name: str
    relative: Path
    root_module: str
    bases: Tuple[ast.expr, ...]
    own_capability: bool
    container: bool


def _flatten_class_name(node: ast.AST) -> List[str]:
    """The dotted parts of a base expression, ignoring parameterization."""
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Attribute):
        head = _flatten_class_name(node.value)
        return head + [node.attr] if head else []
    if isinstance(node, ast.Subscript):
        return _flatten_class_name(node.value)
    return []


def _import_table(tree: ast.AST, module: str) -> Dict[str, Tuple[str, Optional[str]]]:
    """Local name -> (defining module, imported name or ``None`` for a module)."""
    table: Dict[str, Tuple[str, Optional[str]]] = {}
    package = module.rsplit(".", 1)[0]
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                base = package
                for _ in range(node.level - 1):
                    base = base.rsplit(".", 1)[0]
                target = base + ("." + node.module if node.module else "")
            else:
                target = node.module or ""
            for alias in node.names:
                table[alias.asname or alias.name] = (target, alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    table[alias.asname] = (alias.name, None)
                else:
                    head = alias.name.split(".")[0]
                    table[head] = (head, None)
    return table


def _resolve_export(
    target: Tuple[str, str],
    records: Dict[Tuple[str, str], _ClassRecord],
    imports: Dict[str, Dict[str, Tuple[str, Optional[str]]]],
    seen: Optional[Set[Tuple[str, str]]] = None,
) -> Tuple[str, str]:
    """Follow package re-exports until the name reaches its defining module."""
    if target in records:
        return target
    seen = seen or set()
    if target in seen:
        return target
    seen.add(target)
    module, name = target
    table = imports.get(module)
    if not table or name not in table:
        return target
    forwarded = table[name]
    if forwarded[1] is None or forwarded == target:
        return target
    return _resolve_export(
        (forwarded[0], forwarded[1]), records, imports, seen
    )


def _resolve_class_name(
    parts: Sequence[str],
    module: str,
    records: Dict[Tuple[str, str], _ClassRecord],
    imports: Dict[str, Dict[str, Tuple[str, Optional[str]]]],
) -> Optional[Tuple[str, str]]:
    """Resolve a base expression to ``(module, class name)`` when it is local."""
    if not parts:
        return None
    root = parts[0]
    if (module, root) in records:
        base: Tuple[str, Optional[str]] = (module, root)
    elif root in imports.get(module, {}):
        base = imports[module][root]
    else:
        return None
    if len(parts) == 1:
        return _resolve_export((base[0], base[1]), records, imports) if base[1] else None
    current = base[0] + (("." + base[1]) if base[1] else "")
    for attribute in parts[1:-1]:
        current += "." + attribute
    return _resolve_export((current, parts[-1]), records, imports)


def _scope(subject: ExpressionSubject, module: str) -> str:
    """``specific`` for the implementation package, ``generic`` otherwise."""
    prefix = subject.impl_module_prefix
    if prefix and (module == prefix or module.startswith(prefix + ".")):
        return "specific"
    return "generic"


def _capability_class_graph(
    subject: ExpressionSubject,
) -> Tuple[
    Dict[Tuple[str, str], _ClassRecord],
    Dict[Tuple[str, str], Tuple[Tuple[str, str], ...]],
    Dict[Tuple[str, str], bool],
]:
    """Class records, resolved local bases, and whether each is a capability class."""
    records: Dict[Tuple[str, str], _ClassRecord] = {}
    imports: Dict[str, Dict[str, Tuple[str, Optional[str]]]] = {}
    for root_module, module, relative, tree in _module_files(subject):
        imports[module] = _import_table(tree, module)
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            # A dialect or a manager built on one is the composition point: it
            # deliberately combines several capability groups. The rule
            # constrains group classes, not their consumers.
            if node.name.endswith(("Dialect", "Manager")):
                continue
            own = False
            for method in _methods(node):
                if method.name.startswith(CAPABILITY_PREFIX) or method.name.startswith(
                    VALIDATOR_PREFIX
                ):
                    own = True
                elif _is_formatter(method.name):
                    own = True
            markers = _markers(node)
            container = False
            kind = markers.get(KIND_MARKER)
            if kind is not None:
                ok, value = _literal(kind)
                container = ok and value == CONTAINER_KIND
            records[(module, node.name)] = _ClassRecord(
                module=module,
                name=node.name,
                relative=relative,
                root_module=root_module,
                bases=tuple(node.bases),
                own_capability=own,
                container=container,
            )
    resolved: Dict[Tuple[str, str], Tuple[Tuple[str, str], ...]] = {}
    for key, record in records.items():
        found: List[Tuple[str, str]] = []
        for base in record.bases:
            target = _resolve_class_name(
                _flatten_class_name(base),
                record.module,
                records,
                imports[record.module],
            )
            if target is not None and target in records and target not in found:
                found.append(target)
        resolved[key] = tuple(found)
    capability = {key: record.own_capability for key, record in records.items()}
    changed = True
    while changed:
        changed = False
        for key in records:
            if capability[key]:
                continue
            if any(capability[base] for base in resolved[key]):
                capability[key] = True
                changed = True
    return records, resolved, capability


def capability_composition_offenders(subject: ExpressionSubject) -> List[Finding]:
    """Generic classes are pure; specific ones realize one generic at most."""
    records, resolved, capability = _capability_class_graph(subject)
    findings: List[Finding] = []
    derived_from: Dict[Tuple[str, str], List[Tuple[str, str]]] = {}
    for key, record in records.items():
        if not capability[key]:
            continue
        bases = [base for base in resolved[key] if capability[base]]
        scope = _scope(subject, record.module)
        if scope == "generic":
            # A container is the formal model's aggregate of finer domains, so
            # it may compose generic subsets. It still may never borrow a
            # specific class: that is the generic/specific mixing the rule bans.
            for base in bases:
                if record.container and _scope(subject, records[base].module) == "generic":
                    continue
                findings.append(
                    _finding(
                        "GRP-10",
                        record.root_module,
                        record.relative,
                        "generic capability class {0} inherits {1}".format(
                            record.name, records[base].name
                        ),
                    )
                )
            continue
        if len(bases) > 1:
            findings.append(
                _finding(
                    "GRP-10",
                    record.root_module,
                    record.relative,
                    "specific capability class {0} inherits several capability classes".format(
                        record.name
                    ),
                )
            )
        for base in bases:
            if _scope(subject, records[base].module) == "specific":
                findings.append(
                    _finding(
                        "GRP-10",
                        record.root_module,
                        record.relative,
                        "specific capability class {0} inherits specific class {1}".format(
                            record.name, records[base].name
                        ),
                    )
                )
            else:
                derived_from.setdefault(base, []).append(key)
    for generic, specifics in derived_from.items():
        if len(specifics) <= 1:
            continue
        for key in specifics:
            findings.append(
                _finding(
                    "GRP-10",
                    records[key].root_module,
                    records[key].relative,
                    "generic capability class {0} is inherited by several specific classes".format(
                        records[generic].name
                    ),
                )
            )
    return _unique(findings)


def test_capability_classes_do_not_mix_groups(subject: ExpressionSubject) -> None:
    """A generic class is pure; a specific class realizes one generic at most."""
    _assert_against_baseline("GRP-10", capability_composition_offenders(subject), subject)
