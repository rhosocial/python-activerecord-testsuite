# src/rhosocial/activerecord/testsuite/feature/rules/contracts/rule_ids.py
"""The rule registry: what each rule claims, and where it is enforced.

A rule is one checkable claim. Every rule has an identifier, a statement written
in its own words, and the language facts it depends on. Nothing here names a
backend, and nothing here cites an external model -- the identifier and the
statement are the whole contract, so a reader never has to resolve a reference
to learn what is being asserted.

Why the identifiers exist
-------------------------
The same claim is enforced in more than one place: the contract module states
it, a backend bridges that module to its own dialect, and the skill CLI reports
it. When the three drift, the drift is silent -- each looks locally correct. A
stable identifier is the cheapest way to make the drift visible: an annotation
that names a rule which is not in this registry is a typo, and a registry entry
no module annotates is either unimplemented or mis-numbered. Both are findings.

Why each rule declares its language facts
-----------------------------------------
Some claims hold in any language: a capability group that is composed must agree
member for member with the generic one. Others hold only because of how one
language resolves names -- MRO linearisation, protocol membership by method
name, class-body dictionaries. Marking the difference keeps a future backend
from assuming a Python-only rule is universal, and keeps the shared claims
identifiable when the Python reading layer is replaced.

Status vocabulary
-----------------
``enforced``
    A test asserts the rule and currently passes.
``baseline``
    A test asserts the rule and pins known violations by name. New violations
    fail; clearing an entry requires editing the baseline by hand, so a fix
    cannot silently change the score.
``unimplemented``
    The claim is stated, no test asserts it yet. The entry exists so the gap is
    visible rather than implied by absence.
"""

from __future__ import annotations

from typing import Dict, NamedTuple, Tuple


class Rule(NamedTuple):
    """One checkable claim, its language facts, and its enforcement state."""

    identifier: str
    statement: str
    language_facts: Tuple[str, ...]
    status: str
    enforced_by: Tuple[str, ...]


#: Claims that hold in any language: they constrain what a capability group is
#: and what composition means, not how a particular language resolves names.
LANGUAGE_NEUTRAL: Tuple[str, ...] = ("language-neutral",)

#: Facts that exist only in Python. A backend in another language replaces the
#: reading layer, not the claims marked language-neutral.
_MRO = "MRO linearisation (C3)"
_PROTOCOL_ISINSTANCE = "isinstance on a runtime-checkable Protocol"
_INSPECT = "inspect.signature / Parameter.kind"
_CLASS_DICT = "class __dict__ and __module__"
_SOURCE_TEXT = "source text (ast.parse)"

#: The registry. Order is presentation order, not precedence.
RULES: Tuple[Rule, ...] = (
    # -- group identity and composition ------------------------------------
    Rule(
        "GRP-01",
        "A capability member is identified by group, name, role and the "
        "expression class its parameter addresses; one address is one member, "
        "so the same name in two groups is one repeated declaration rather than "
        "two same-named members. The expression class is read from the "
        "parameter's annotation -- the parameter's *name* carries no identity, "
        "as 29 SQLite formatters all take one called ``data_type`` and each "
        "addresses a different class -- and a member annotated with the shared "
        "base is reported as under-specified rather than as colliding.",
        LANGUAGE_NEUTRAL,
        "enforced",
        (
            "core-not-mirrored::test_member_identity.py::"
            "test_one_address_is_one_member",
        ),
    ),
    Rule(
        "GRP-02",
        "A composed generic group agrees with the specific one member for "
        "member: nothing is lost, nothing is added, nothing changes identity.",
        LANGUAGE_NEUTRAL,
        "enforced",
        (
            "core-not-mirrored::test_group_member_contract.py",
        ),
    ),
    Rule(
        "GRP-03",
        "An un-composed generic group is inaccessible from anywhere in the "
        "specific partition: its members may not be borrowed into a "
        "specific-owned group, nor smuggled into an already composed generic "
        "group. The check scans specific class bodies, which covers the first "
        "half; the second half needs the resolved surface and is ``GRP-04``.",
        LANGUAGE_NEUTRAL,
        "baseline",
        ("core-not-mirrored::test_uncomposed_group_inaccessible.py::"
         "SQLITE_BORROWING_BASELINE",),
    ),
    Rule(
        "GRP-04",
        "The groups a specific dialect lacks are exactly the groups it may not "
        "borrow from, which is what keeps 'absent' and 'refused' distinguishable. "
        "Judged per group: an un-composed group must be empty on the resolved "
        "surface, not merely absent from the classes this repository owns.",
        LANGUAGE_NEUTRAL,
        "enforced",
        (
            "core-not-mirrored::test_uncomposed_group_inaccessible.py::"
            "test_uncomposed_group_is_empty_on_the_resolved_surface",
        ),
    ),
    Rule(
        "GRP-05",
        "An override changes the implementation, never the identity. Because "
        "the parameter shape is fixed by the role -- a switch takes no argument "
        "and a validator follows the formatter that uses it -- an override that "
        "changes the signature has changed the identity.",
        (_INSPECT,),
        "baseline",
        (
            "core-not-mirrored::test_group_member_contract.py",
        ),
    ),
    Rule(
        "GRP-06",
        "Group naming separates the shared vocabulary from one backend's "
        "proprietary vocabulary: a provider under the generic dialect package "
        "groups as generic:<group>, a provider under an implementation package "
        "groups as <backend>:<group>, and no dialect may group shared "
        "vocabulary under core:.",
        (_CLASS_DICT,),
        "baseline",
        ("core-not-mirrored::test_capability_group_naming.py",),
    ),
    Rule(
        "GRP-07",
        "A generic class that a dialect composes contributes every public "
        "member it declares; a partial group means the dialect never opted in, "
        "not that it opted in selectively.",
        (_MRO,),
        "enforced",
        (
            "core-not-mirrored::test_group_member_contract.py",
        ),
    ),
    Rule(
        "GRP-08",
        "A specific class may not reuse a generic member name unless the "
        "generic class declaring it is composed. Borrowing the name without "
        "the group makes 'the dialect answers yes' and 'the dialect has no such "
        "group' true at the same time, which is the case a membership check "
        "cannot see.",
        (_MRO, _PROTOCOL_ISINSTANCE),
        "baseline",
        (
            "core-not-mirrored::test_group_member_contract.py",
        ),
    ),
    Rule(
        "GRP-09",
        "A member no composed generic class declares is an additional "
        "capability and must resolve to the concrete backend's own group, never "
        "into a generic group.",
        (_CLASS_DICT,),
        "enforced",
        (
            "core-not-mirrored::test_group_member_contract.py",
        ),
    ),
    Rule(
        "GRP-10",
        "Capability classes never mix groups: a generic class is pure, a "
        "specific class is pure or derives from exactly one generic class, "
        "and one generic class is derived from by at most one specific class.",
        (_MRO, _CLASS_DICT),
        "enforced",
        ("contracts/capability.py::test_capability_classes_do_not_mix_groups",),
    ),
    # -- resolution ---------------------------------------------------------
    Rule(
        "RSV-01",
        "One member is declared by at most one specific class in a dialect. "
        "Several declarers make the winner an accident of ordering that the "
        "capability layer reports as agreement.",
        (_MRO,),
        "baseline",
        ("core-not-mirrored::test_member_resolution.py::SQLITE_RSV01_BASELINE",),
    ),
    Rule(
        "RSV-02",
        "One member does not span several generic groups. Several declarers in "
        "different groups is not a naming collision but a contradiction: the "
        "same component cannot be in two disjoint subsets.",
        (_MRO,),
        "baseline",
        ("core-not-mirrored::test_member_resolution.py::SQLITE_RSV02_KNOWN_PAIRS",),
    ),
    Rule(
        "RSV-03",
        "The effective provider of a member is decided by the linear order "
        "alone, so two dialects that resolve the same name agree on which "
        "declaration is in force.",
        (_MRO,),
        "enforced",
        (
            "core-not-mirrored::test_member_resolution.py::"
            "test_resolution_returns_exactly_one_provider_per_member",
        ),
    ),
    # -- capability switch discipline --------------------------------------
    Rule(
        "SW-01",
        "A capability switch answers a question about the dialect, so it takes "
        "no argument. A switch that takes a parameter is a policy decision in "
        "disguise: the caller would have to know the value it exists to supply.",
        (_SOURCE_TEXT,),
        "baseline",
        ("contracts/capability.py::test_capability_switches_take_no_arguments",),
    ),
    # ``baseline`` rather than ``enforced``: the claim is asserted and passes,
    # but nothing yet reads the module's ``RULE_IDS`` annotation back, and the
    # registry check that would catch that gap is what is still being fixed.
    Rule(
        "SW-02",
        "A capability is consulted while formatting, not while constructing. A "
        "constructor that asks has already decided for a dialect it was never "
        "given, and that decision is invisible to a caller that swaps dialects "
        "later.",
        (_SOURCE_TEXT,),
        "baseline",
        (
            "contracts/capability.py::"
            "test_capabilities_are_read_when_formatting_not_before",
        ),
    ),
    # -- master gate --------------------------------------------------------
    #
    # The migration baseline holds these claims. Every group is being classified
    # in parallel with the framework change, so the rules assert today's state
    # and fail on a new violation rather than claiming the surface is already
    # conformant. ``MG-08``/``MG-09``/``MG-10`` keep their run-time half
    # (snapshot fields, four answers, composition) in the core mechanism tests;
    # only the statically checkable half is claimed here.
    Rule(
        "MG-01",
        "Every capability group states whether it is gated, explicitly ungated "
        "or a container; a group that states none of these is a finding, not "
        "'no gate', because a silent absence cannot be told from a decision "
        "nobody recorded.",
        (_SOURCE_TEXT,),
        "baseline",
        (
            "contracts/capability.py::"
            "test_every_capability_group_declares_a_gate_or_container",
        ),
    ),
    Rule(
        "MG-02",
        "Gate discovery is direct: the switch and gate validator are written "
        "down in the group, never fetched with ``getattr`` or assembled from a "
        "string at run time, and a formatter goes through the validator rather "
        "than calling the gate switch itself.",
        (_SOURCE_TEXT,),
        "baseline",
        ("contracts/capability.py::test_gate_discovery_is_direct_not_dynamic",),
    ),
    Rule(
        "MG-03",
        "A gated group declares at most one parameterless gate switch, and a "
        "gate validator that lives in the same group and reads that switch. A "
        "switch with arguments is a policy decision in disguise, and a validator "
        "reading another switch does not gate this group.",
        (_SOURCE_TEXT,),
        "baseline",
        ("contracts/capability.py::test_gate_switch_and_validator_live_in_the_group",),
    ),
    Rule(
        "MG-04",
        "Gate coverage is complete: every formatter a gated group declares calls "
        "the group's gate validator before it spells anything, so a closed gate "
        "leaves no formatter that can still render the unsupported form.",
        (_SOURCE_TEXT,),
        "baseline",
        ("contracts/capability.py::test_every_formatter_goes_through_the_gate",),
    ),
    Rule(
        "MG-05",
        "A container holds members belonging to finer domains and answers no "
        "single capability question, so it declares neither a gate marker nor a "
        "gate validator.",
        (_SOURCE_TEXT,),
        "baseline",
        ("contracts/capability.py::test_a_container_declares_no_gate",),
    ),
    Rule(
        "MG-06",
        "A gate member is declared once, by the group whose address it spells: "
        "no same-named pseudo-gate, alias or cross-group borrowing, keyed by the "
        "provider's module path together with the group id.",
        (_SOURCE_TEXT, _CLASS_DICT),
        "baseline",
        ("contracts/capability.py::test_no_pseudo_gate_outside_the_owning_group",),
    ),
    Rule(
        "MG-07",
        "A backend may override the gate switch, and the group's gate validator "
        "then reads the override because the call is a direct attribute read on "
        "``self``. A class that redefines the validator without reading the "
        "switch has bypassed the group's gate.",
        (_SOURCE_TEXT, _MRO),
        "baseline",
        ("contracts/capability.py::test_an_override_keeps_the_group_gate",),
    ),
    Rule(
        "MG-08",
        "The marker fields are declarations, not computations: a gate is "
        "``True``, a non-empty validator name or ``False``, a group id is a "
        "non-empty string, and a kind is a known literal, all written in the "
        "class body. The snapshot fields and the four answers they feed are "
        "asserted by the core mechanism tests, not here.",
        (_SOURCE_TEXT,),
        "baseline",
        ("contracts/capability.py::test_gate_markers_are_literals",),
    ),
    Rule(
        "MG-09",
        "Group identity and classification agree: an explicit group id is a "
        "stable lower-case address rather than a display label, and one group "
        "does not declare both a gate and an ungated or container decision. The "
        "group vocabulary decisions themselves are asserted where each backend "
        "lives.",
        (_SOURCE_TEXT, _CLASS_DICT),
        "baseline",
        ("contracts/capability.py::test_group_identity_and_classification_agree",),
    ),
    Rule(
        "MG-10",
        "Whether a group is present is decided by declaration and composition, "
        "never by a shape test: no ``hasattr``/``getattr`` probe for a capability "
        "member and no ``isinstance`` of a dialect against a capability protocol "
        "or mixin.",
        (_SOURCE_TEXT, _MRO, _PROTOCOL_ISINSTANCE),
        "baseline",
        ("contracts/capability.py::test_no_shape_test_decides_a_group",),
    ),
    # -- expression namespace ----------------------------------------------
    Rule(
        "NAM-01",
        "An expression node lives in the subject's expression namespace and "
        "nowhere else in its trees; a node declared elsewhere has no separator "
        "between it and the rest of the tree.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/naming.py",),
    ),
    Rule(
        "NAM-02",
        "The side that owns proprietary vocabulary writes its own name in front "
        "of every node it declares, and never reuses a shared expression name.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/ownership.py",),
    ),
    Rule(
        "NAM-03",
        "A generic-side name that merely looks like some backend's is not "
        "recognised as that backend's: the generic side is defined not to know "
        "one exists.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/ownership.py",),
    ),
    # -- source-shape discipline -------------------------------------------
    Rule(
        "SRC-01",
        "Imports run one way: the generic side never names an implementation "
        "package, and every import into one is foreign.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/imports.py",),
    ),
    Rule(
        "SRC-02",
        "No global statement anywhere in the backend tree.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/retired.py",),
    ),
    Rule(
        "SRC-03",
        "No dynamic identity lookup in a backend expression tree.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/explicit.py",),
    ),
    Rule(
        "SRC-04",
        "Validation checks observe the dialect as it is; a check that "
        "monkeypatches the subject under test asserts against a dialect that "
        "no caller will ever run.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/monkeypatch.py",),
    ),
    Rule(
        "SRC-05",
        "A backend never names another backend: one implementation package "
        "references neither its sibling's modules, its config, nor its "
        "dialect, and the reverse is equally a defect. Relative imports are "
        "resolved through their module first, and a dynamic import with a "
        "literal argument is read the same way, so the spelling does not "
        "decide whether the reference is seen.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/imports.py::test_no_backend_imports_another_backend",),
    ),
    Rule(
        "SRC-06",
        "Every Python file in a backend namespace parses. A file the "
        "interpreter cannot read asserts nothing and would silently hide every "
        "rule that looks at it, so a parse failure is itself the finding -- "
        "never a file to skip.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/source.py::test_every_source_file_parses",),
    ),
    Rule(
        "SRC-07",
        "No backend source computes an identity from a spelling, or a program "
        "from code: getattr/setattr and their family (hasattr/delattr), "
        "eval/exec and __import__ are absent from the whole namespace, shipped "
        "examples included. The ban is on the use, not the call -- aliasing "
        "one and calling it later is the same construct.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/source.py::test_no_dynamic_constructs",),
    ),
    Rule(
        "SRC-08",
        "Inside a formatter no branch is decided by the shape of a spelling: "
        "prefix, suffix, split, partition, search and substring tests are "
        "absent from every format_* and _format_* method, nested helpers "
        "included, because a name is not an identity and a rename must not "
        "change rendering. Equality, membership in a set of exact values, "
        "case normalisation and tidy-up stripping are allowed -- the value "
        "object decides.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/formatter_purity.py",),
    ),
    Rule(
        "SRC-09",
        "SQL-producing behaviour is named format and nothing else: render, "
        "build and their variants are absent from every identifier in the "
        "backend namespace -- functions, methods, classes, parameters, "
        "attributes and assigned names -- because a second verb forks the "
        "vocabulary an override resolves by name. rebuild is a different word "
        "and is not a violation.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/source.py::test_backend_vocabulary_uses_format_only",),
    ),
    Rule(
        "SRC-10",
        "A formatter's expression parameter is annotated: no Any, no object, "
        "no missing annotation. The parameter name carries no identity; the "
        "annotation does. The stricter claim -- that the annotation names the "
        "owning expression class or its family base -- is recorded in the "
        "shared formalization rule and awaits its own enforcement.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/expression.py::test_formatter_parameters_are_typed",),
    ),
    Rule(
        "SRC-11",
        "Tests instantiate expressions directly: no helper named _action, "
        "_merge, _update or _insert, and no _make/_build/_render expression "
        "factory, stands between a test and the expression class it exercises. "
        "The class is the constructor; a wrapper hides which node a test builds "
        "and drifts from the node it was meant to exercise.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/source.py::test_expressions_are_instantiated_directly",),
    ),
    Rule(
        "SRC-12",
        "Comments and docstrings name the SQL-producing behaviour format and "
        "nothing else: render, build and their variants are absent from the "
        "prose of the subject's whole source tree (core scans the whole "
        "package, a backend its own implementation tree). rebuild is a "
        "different word, built-in is a fixed compound, and an engine name with "
        "underscores is one token, so none of them is a violation.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/source.py::test_prose_uses_format_only",),
    ),
    # -- reporting ----------------------------------------------------------
    Rule(
        "RPT-01",
        "Group-level reporting partitions the shared groups into equal and "
        "different, covering each exactly once and never listing a key the diff "
        "did not compute.",
        LANGUAGE_NEUTRAL,
        "baseline",
        ("core-not-mirrored::test_dialect_diff_group_reporting.py",),
    ),
    # -- suggestion shape ---------------------------------------------------
    Rule(
        "SUG-01",
        "A suggestion value reports exactly one of valued / absorbed / absent. "
        "A family-local word (actions, unavailable, no-action) is not a fourth "
        "state: a caller comparing states across families can no longer tell "
        "which answers mean the same thing.",
        (_SOURCE_TEXT,),
        "baseline",
        ("contracts/suggestion.py::test_a_value_state_is_one_of_the_three",),
    ),
    Rule(
        "SUG-02",
        "A structural skip -- the backend implements no such protocol -- is "
        "reported by the resolver, never carried by the value. no-protocol and "
        "missing-protocol describe the backend, so a value that contains one has "
        "turned an unanswered question into an answer.",
        (_SOURCE_TEXT,),
        "baseline",
        ("contracts/suggestion.py::test_a_structural_skip_is_not_a_value",),
    ),
    Rule(
        "SUG-03",
        "Every suggest_* implementation lives under the fixed suggestion "
        "namespace. A method with the contract's name elsewhere looks like a "
        "decision point and cannot be called as one, which is worse than either "
        "a clearly private helper or a real point.",
        (_SOURCE_TEXT,),
        "baseline",
        ("contracts/suggestion.py::test_suggestion_methods_live_in_the_fixed_namespace",),
    ),
    Rule(
        "SUG-04",
        "The protocol class, its method and the point it names agree: "
        "<Point>SuggestionSupport declares suggest_<point>, and a family "
        "protocol only groups methods that answer the same request schema. A "
        "method naming a different question is a different decision point "
        "wearing the class's name.",
        (_SOURCE_TEXT, _CLASS_DICT),
        "baseline",
        ("contracts/suggestion.py::test_the_class_the_method_and_the_point_agree",),
    ),
    Rule(
        "SUG-05",
        "Suggestion methods are synchronous. A suggestion is a value; waiting "
        "for one is execution, and executing belongs to the layer that calls the "
        "suggestion, not to the answer.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/suggestion.py::test_suggestions_are_synchronous",),
    ),
    Rule(
        "SUG-06",
        "A capability switch or probe takes no suggestion value and no "
        "suggestion request. Capability is the fixed point suggestions derive "
        "from; a capability that reads policy has made the dependency circular.",
        (_SOURCE_TEXT,),
        "enforced",
        ("contracts/suggestion.py::test_a_capability_never_takes_a_suggestion",),
    ),
    Rule(
        "SUG-07",
        "A collection suggestion declares whether it is published and answers "
        "a three-valued verdict. 'Not a member of this catalogue' and 'this "
        "backend publishes no catalogue' are different answers, and a plain "
        "list cannot tell them apart.",
        (_SOURCE_TEXT,),
        "baseline",
        ("contracts/suggestion.py::test_a_collection_publishes_its_members",),
    ),
    Rule(
        "SUG-08",
        "A suggestion method returns a suggestion value. A bare False or None "
        "puts the answer's status in the payload slot, so a refusal and an "
        "absent answer cannot be told apart by a caller that only reads the "
        "return value.",
        (_SOURCE_TEXT,),
        "baseline",
        ("contracts/suggestion.py::test_a_suggestion_returns_a_value_not_a_boolean",),
    ),
)

#: Every identifier, for membership checks.
IDENTIFIERS: Tuple[str, ...] = tuple(rule.identifier for rule in RULES)

#: Identifier to rule, for annotation checks.
BY_IDENTIFIER: Dict[str, Rule] = {rule.identifier: rule for rule in RULES}

#: Rules with no enforcement yet, as a ready-made gap list.
UNIMPLEMENTED: Tuple[str, ...] = tuple(
    rule.identifier for rule in RULES if rule.status == "unimplemented"
)