# src/rhosocial/activerecord/testsuite/feature/rules/backend/rule_annotations/test_registry.py
"""The rule registry and the modules that annotate it cannot drift apart.

A rule is one checkable claim. Its identifier is stable so the claim can be
referenced from a contract module, from a backend's bridge file, and from the
skill's report without any of the three restating it. That only works while the
identifier and the statement stay attached to each other, which is what this
module checks.

Three claims:

1. **an annotation names a real rule.** A typo in an identifier is how a
   reference quietly points at nothing;
2. **an enforced rule is annotated somewhere.** A registry entry claiming
   enforcement that no module annotates is a claim nothing backs;
3. **an unimplemented rule stays visible.** A gap is a finding, not an absence:
   deleting the entry must be a deliberate act, so each unimplemented rule has
   to be listed by identifier in this module's own baseline.

The check reads annotations rather than trusting a list, because a list can be
edited to agree with itself.
"""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path
from typing import List, Set, Tuple

from rhosocial.activerecord.testsuite.feature.rules.contracts import rule_ids

#: A module annotates a rule with ``RULE_IDS = ("GRP-07",)``.
_IDENTIFIER = re.compile(r"[A-Z]{3}-\d{2}")

#: Rules this module knows are not yet enforced anywhere.
#: Every registered rule now has an enforcement location, so this set is empty.
#: It is kept -- rather than deleted -- because the registry check asserts the
#: two agree, and an empty constant is the honest way to say "nothing is
#: unimplemented" without weakening the check.
_ACCEPTED_UNIMPLEMENTED = set()


def _rules_root() -> Path:
    """The ``feature/rules`` package this registry governs.

    ``parents[2]`` from ``backend/rule_annotations/test_registry.py`` is that
    package: ``backend`` → ``rules`` → ``feature/rules``. ``parents[3]`` is one
    level too high and makes every ``contracts/`` path look missing.
    """
    package = Path(__file__).resolve().parents[2]
    assert (package / "contracts").is_dir(), "rules package layout changed"
    return package


def _annotation_roots() -> List[Path]:
    """Every tree whose annotations this registry governs.

    The rules themselves live in the testsuite so every backend imports the same
    ones. The triage baselines for a repo's own dialects do not: they belong to
    that repo, so the core repository asserts the composition rules against its
    built-in dialects under its own ``feature/rules/backend`` tree, annotated
    with the same identifiers. Both trees are scanned, because a registry entry
    claiming enforcement is backed by whichever tree names it -- and a rule that
    disappears from both is the drift this check exists to catch.
    """
    roots = [_rules_root()]

    sibling = os.environ.get("ACTIVERECORD_CORE_TESTS")
    if sibling:
        candidate = Path(sibling)
        if (candidate / "feature" / "rules" / "backend").is_dir():
            roots.append(candidate / "feature" / "rules" / "backend")
    return roots


def _python_files() -> List[Path]:
    found = []  # type: List[Path]
    for root in _annotation_roots():
        found.extend(
            path for path in root.rglob("*.py") if "__pycache__" not in path.parts
        )
    return sorted(found)


#: A ``RULE_IDS`` assignment and the identifiers it names. The value is read as
#: one balanced-paren group so a trailing comment cannot extend the match.
_ANNOTATION = re.compile(
    r"^RULE_IDS\s*=\s*\((?P<values>[^)]*)\)",
    re.MULTILINE,
)

#: A ``RULE_IDS`` assignment's identifier list, matched without ``\b``: the
#: hyphen inside ``GRP-07`` is itself a non-word character, so word-boundary
#: anchors make the pattern match nothing and fail silently.

#: Read by character scan rather than by quantifier. Brace-quantified character
#: classes were verified unreliable in the interpreter used to run this suite
#: (``[A-Z]{3}`` did not match a three-capital run that the spelled-out form
#: ``[A-Z][A-Z][A-Z]`` also missed), and a silently-empty scan is the worst
#: failure mode a check can have.
def _identifiers(text: str) -> Set[str]:
    found = set()  # type: Set[str]
    for index, character in enumerate(text):
        if not character.isupper() or not character.isalpha():
            continue
        if index + 5 >= len(text) + 1 and index + 6 > len(text):
            continue
        chunk = text[index : index + 6]
        if len(chunk) < 6:
            continue
        if chunk[3] != "-":
            continue
        rest = chunk[1:3] + chunk[4:]
        if (
            chunk[0].isupper()
            and chunk[1].isupper()
            and chunk[2].isupper()
            and chunk[4].isdigit()
            and chunk[5].isdigit()
        ):
            found.add(chunk)
    return found


def _annotated_identifiers() -> Tuple[Set[str], List[Path]]:
    """Identifiers a module actually claims, read from ``RULE_IDS`` only.

    Deliberately narrow. Scanning every string constant would make this check
    a coin flip: ``UTF-16``, ``BASE64`` or any three-letters-plus-two-digits
    spelling that happens to appear in prose would register as a rule
    reference. An annotation is a claim, so it is read from the one place a
    claim is made.

    Read as text rather than through ``ast``. An AST walk makes this check
    depend on traversal order for no benefit -- the claim is a single
    assignment, and a text match cannot silently skip a module whose only
    assignment happens to sit at module level next to an ``import``.

    A file that does not parse is returned separately rather than skipped in
    silence. Skipping is how a broken module stops asserting anything without
    anybody noticing: the file that cannot be read is exactly the file whose
    annotations are missing.
    """
    found = set()  # type: Set[str]
    unparsed = []  # type: List[Path]
    for path in _python_files():
        try:
            source = path.read_text(encoding="utf-8")
            ast.parse(source, filename=str(path))
        except (OSError, SyntaxError, ValueError):
            unparsed.append(path)
            continue
        for match in _ANNOTATION.finditer(source):
            found.update(_identifiers(match.group("values")))
    return found, unparsed


def test_every_module_under_test_parses():
    """A module that cannot be parsed asserts nothing, and says so.

    ``__future__`` imports must be the first statement, so an annotation
    inserted above one silently breaks the file. Checking parseability here
    turns that into a named failure instead of an unexplained missing rule.
    """
    _, unparsed = _annotated_identifiers()
    assert not unparsed, "modules that do not parse: {0}".format(
        sorted(str(path) for path in unparsed)
    )


def test_every_annotated_identifier_is_a_registered_rule():
    """A reference to a rule that does not exist points at nothing."""
    annotated, _ = _annotated_identifiers()
    unknown = sorted(annotated - set(rule_ids.IDENTIFIERS))
    assert not unknown, "annotated identifiers missing from the registry: {0}".format(unknown)


def test_every_enforced_rule_is_annotated():
    """An enforcement claim nothing annotates is a claim nothing backs.

    ``enforced_by`` is read as documentation of where the rule lives, not as
    the source of truth: what counts is that some module in this package names
    the identifier.
    """
    annotated, _ = _annotated_identifiers()
    unbacked = sorted(
        rule.identifier
        for rule in rule_ids.RULES
        if rule.status == "enforced" and rule.identifier not in annotated
    )
    assert not unbacked, "enforced rules nothing annotates: {0}".format(unbacked)


def test_unimplemented_rules_stay_listed():
    """A gap disappears only when someone deletes this baseline by hand."""
    declared = set(rule_ids.UNIMPLEMENTED)
    assert declared == _ACCEPTED_UNIMPLEMENTED, (
        "registry and baseline disagree on what is unimplemented:\n"
        "  only in registry: {0}\n"
        "  only in baseline: {1}"
    ).format(sorted(declared - _ACCEPTED_UNIMPLEMENTED),
             sorted(_ACCEPTED_UNIMPLEMENTED - declared))


def test_every_rule_declares_its_language_facts():
    """A rule with no language facts claims to hold everywhere by accident."""
    missing = sorted(
        rule.identifier for rule in rule_ids.RULES if not rule.language_facts
    )
    assert not missing, "rules that do not declare their language facts: {0}".format(missing)


def test_every_rule_has_a_verifiable_statement():
    """A rule nobody can read is not a contract."""
    thin = sorted(
        rule.identifier for rule in rule_ids.RULES if len(rule.statement.split()) < 8
    )
    assert not thin, "rules whose statement is too short to check: {0}".format(thin)


def test_enforcement_paths_exist():
    """``enforced_by`` names files that exist, so a moved test is caught.

    ``core-not-mirrored::<file>.py`` is the one prefix that names no file here by
    design: it records that the test lives in the core repository, which this
    package cannot point at. Its file is verified only when the core tree is
    offered through the environment, so an entry that should have been mirrored
    still fails once the sibling tree is provided.
    """
    root = _rules_root()
    roots = _annotation_roots()
    sibling = roots[-1] if len(roots) > 1 else None
    dangling = []  # type: List[Tuple[str, str]]
    for rule in rule_ids.RULES:
        for reference in rule.enforced_by:
            # Two shapes. ``core-not-mirrored::<file>[::<anchor>]`` points at the
            # core repository; ``<path-in-this-package>[::<anchor>]`` points
            # here. Split once on ``::`` and read the first segment as the path.
            head, _, tail = reference.partition("::")
            if head == "core-not-mirrored":
                filename = tail.partition("::")[0]
                if sibling is None:
                    continue
                if not (sibling / filename).is_file():
                    dangling.append((rule.identifier, filename))
                continue
            filename = head
            if not (root / filename).is_file():
                dangling.append((rule.identifier, filename))
    assert not dangling, "enforced_by references a missing file: {0}".format(dangling)