# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/explain_format/test_explain_format_contract.py
"""The EXPLAIN-format suggestion contract, exercised on every adapted dialect.

A backend either implements ``ExplainFormatSuggestionSupport`` or is
structurally skipped: absence is ``implemented=False`` with no answer, never an
``absent`` value. An implemented dialect answers one facts-only request with a
guarded value:

* C0 -- protocol presence <=> ``implemented=True`` and a value-class answer;
  protocol absence <=> ``implemented=False`` and ``answer=None``;
* C1 -- the answer is a frozen dataclass with exactly the six contract fields;
* C2 -- the format vocabulary is closed (``ExplainFormat`` members or ``None``);
* C3 -- a named format or alternative passes its capability switch;
* C4 -- a refusal is an absent value that names alternatives, never a format;
* C5 -- an available preference is honoured;
* C6 -- an unavailable preference is refused when ``strict=True``;
* C7 -- an unavailable preference downgrades when ``strict=False``, and the
  downgrade is reported with ``honoured=False``;
* C8 -- every requested property appears in ``property_reports``;
* C9 -- ``analyze=True`` may change the answer but never escapes C3;
* C10 -- the version matrix, when a backend contributes historical dialects.

C11 asserts the consumer (``ExplainOptions.resolve``) and lives in core's own
tests. The method's home in ``impl/<backend>/suggestion/`` and the "table facts
do not change the format" rule are checked at the end of this module.
"""

import dataclasses

import pytest
from rhosocial.activerecord.backend.suggestion import (
    ExplainFormat,
    ExplainFormatRequest,
    ExplainFormatSuggestion,
    ExplainPlanMode,
    ExplainProperty,
    ExplainTableFact,
    SuggestionAnswerStatus,
    SuggestionValueState,
    resolve_explain_format_suggestion,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    ExplainFormatSuggestionSupport,
)

_FORMATS = tuple(ExplainFormat)

#: The capability probe behind each format, as the shared EXPLAIN vocabulary
#: names it. Lambdas keep this a static table rather than a runtime lookup.
_SWITCHES = {
    ExplainFormat.TEXT: lambda dialect: dialect.supports_explain_format_text(),
    ExplainFormat.JSON: lambda dialect: dialect.supports_explain_format_json(),
    ExplainFormat.XML: lambda dialect: dialect.supports_explain_format_xml(),
    ExplainFormat.YAML: lambda dialect: dialect.supports_explain_format_yaml(),
    ExplainFormat.TREE: lambda dialect: dialect.supports_explain_format_tree(),
    ExplainFormat.TRADITIONAL: lambda dialect: dialect.supports_explain_format_traditional(),
}

_ANSWER_FIELDS = (
    "status",
    "state",
    "format",
    "alternatives",
    "reason",
    "property_reports",
)


def _supports(dialect, fmt):
    return bool(_SWITCHES[fmt](dialect))


def _supported_formats(dialect):
    return tuple(fmt for fmt in _FORMATS if _supports(dialect, fmt))


def _unavailable_formats(dialect):
    return tuple(fmt for fmt in _FORMATS if not _supports(dialect, fmt))


def _resolution(dialect, request=None):
    return resolve_explain_format_suggestion(
        dialect, ExplainFormatRequest() if request is None else request
    )


def _answer(dialect, request=None):
    resolution = _resolution(dialect, request)
    if not resolution.implemented:
        pytest.skip("dialect has no EXPLAIN-format suggestion protocol")
    assert resolution.answer is not None
    return resolution.answer


def _requests(dialect):
    """The requests every implemented dialect is asked in the generic checks."""
    yield ExplainFormatRequest()
    yield ExplainFormatRequest(analyze=True, plan_mode=ExplainPlanMode.ACTUAL)
    for fmt in _supported_formats(dialect):
        yield ExplainFormatRequest(preferred=fmt, strict=True)
    for fmt in _unavailable_formats(dialect):
        yield ExplainFormatRequest(preferred=fmt, strict=True)
        yield ExplainFormatRequest(
            preferred=fmt,
            strict=False,
            requested=(ExplainProperty.FORMAT,),
        )


def _answers(dialect):
    if not isinstance(dialect, ExplainFormatSuggestionSupport):
        pytest.skip("dialect has no EXPLAIN-format suggestion protocol")
    for request in _requests(dialect):
        yield _answer(dialect, request)


def _named_formats(answer):
    named = () if answer.format is None else (answer.format,)
    return named + answer.alternatives


# ---------------------------------------------------------------------------
# C0-C10: the shared contract
# ---------------------------------------------------------------------------


def test_c0_protocol_presence_matches_resolution(explain_format_dialect):
    """A present protocol answers; an absent one is a structural skip."""
    dialect = explain_format_dialect
    resolution = _resolution(dialect)

    assert resolution.implemented == isinstance(dialect, ExplainFormatSuggestionSupport)
    if resolution.implemented:
        assert isinstance(resolution.answer, ExplainFormatSuggestion)
        assert _supported_formats(dialect), (
            f"{type(dialect).__name__} implements the EXPLAIN-format protocol but "
            f"advertises no usable format. A dialect with nothing to offer must "
            f"stay a structural skip instead of answering a refusal with no "
            f"alternative."
        )
    else:
        assert resolution.answer is None


def test_c1_the_answer_is_one_frozen_value(explain_format_dialect):
    """The answer is a frozen dataclass with exactly the contract's fields."""
    answer = _answer(explain_format_dialect)

    assert dataclasses.is_dataclass(answer) and not isinstance(answer, type)
    assert answer.__dataclass_params__.frozen
    assert [field.name for field in dataclasses.fields(answer)] == list(_ANSWER_FIELDS)
    with pytest.raises(dataclasses.FrozenInstanceError):
        answer.reason = "mutated"


def test_c2_the_format_vocabulary_is_closed(explain_format_dialect):
    """A format is an ``ExplainFormat`` member, never a private string."""
    for answer in _answers(explain_format_dialect):
        assert answer.format is None or isinstance(answer.format, ExplainFormat), (
            f"{type(answer.format).__name__} {answer.format!r} is not an " f"ExplainFormat member"
        )
        for alternative in answer.alternatives:
            assert isinstance(alternative, ExplainFormat), (
                f"{type(alternative).__name__} {alternative!r} is not an " f"ExplainFormat member"
            )


def test_c3_a_named_format_passes_its_capability_switch(explain_format_dialect):
    """The answer never names a format the dialect says it cannot render."""
    dialect = explain_format_dialect
    for answer in _answers(dialect):
        unsupported = [fmt for fmt in _named_formats(answer) if not _supports(dialect, fmt)]
        assert unsupported == [], (
            f"{type(dialect).__name__} named {[fmt.value for fmt in unsupported]} "
            f"while the matching supports_explain_format_* switch is False"
        )


def test_c4_a_refusal_is_an_absent_value_with_alternatives(explain_format_dialect):
    """A refusal names what the caller can do instead; it never names a format."""
    for answer in _answers(explain_format_dialect):
        if answer.status is not SuggestionAnswerStatus.REFUSED:
            continue
        assert answer.state is SuggestionValueState.ABSENT
        assert answer.format is None
        assert answer.alternatives, "a refusal without alternatives is a dead end"
        assert answer.format not in answer.alternatives
        assert answer.reason, "a refusal explains why; the status alone is not a reason"


def test_c4_the_value_cannot_express_a_bare_refusal():
    """The shared value, not only the backends, guards the refusal shape."""
    with pytest.raises(ValueError):
        ExplainFormatSuggestion(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.ABSENT,
        )


def test_c5_an_available_preference_is_honoured(explain_format_dialect):
    """When the caller names a format the dialect has, it is the answer."""
    dialect = explain_format_dialect
    available = _supported_formats(dialect)
    if not available:
        pytest.skip("dialect advertises no EXPLAIN format")
    for fmt in available:
        answer = _answer(dialect, ExplainFormatRequest(preferred=fmt, strict=True))
        assert answer.status is SuggestionAnswerStatus.SATISFIED, (
            f"{fmt.value} is advertised as supported but a strict preference for " f"it was refused"
        )
        assert answer.format is fmt


def test_c6_a_strict_unavailable_preference_is_refused(explain_format_dialect):
    """``strict=True`` turns an impossible preference into a refusal."""
    dialect = explain_format_dialect
    unavailable = _unavailable_formats(dialect)
    if not unavailable:
        pytest.skip("every format is available, so a strict refusal cannot be asked for")
    for fmt in unavailable:
        answer = _answer(dialect, ExplainFormatRequest(preferred=fmt, strict=True))
        assert answer.status is SuggestionAnswerStatus.REFUSED, (
            f"strict preference for unavailable {fmt.value} answered "
            f"{answer.status.value!r} with format {answer.format!r}"
        )


def test_c7_a_lenient_unavailable_preference_leaves_a_trace(explain_format_dialect):
    """A lenient downgrade is allowed, but it must be reported as not honoured."""
    dialect = explain_format_dialect
    unavailable = _unavailable_formats(dialect)
    if not unavailable:
        pytest.skip("every format is available, so there is nothing to downgrade")
    for fmt in unavailable:
        answer = _answer(
            dialect,
            ExplainFormatRequest(
                preferred=fmt,
                strict=False,
                requested=(ExplainProperty.FORMAT,),
            ),
        )
        assert answer.status is SuggestionAnswerStatus.SATISFIED, (
            f"a lenient preference for unavailable {fmt.value} was refused; only "
            f"strict=True refuses when an alternative exists"
        )
        if answer.format is not None:
            assert _supports(dialect, answer.format)
        reports = {report.name: report for report in answer.property_reports}
        report = reports.get(ExplainProperty.FORMAT.value)
        assert report is not None, (
            "the downgraded format was not reported; a caller cannot tell it "
            "from an honoured preference"
        )
        assert report.honoured is False


def test_c8_every_requested_property_is_reported(explain_format_dialect):
    """The request's ``requested`` members are all answered, in one place."""
    requested = (
        ExplainProperty.FORMAT,
        ExplainProperty.ANALYZE,
        ExplainProperty.ACTUAL_PLAN,
        ExplainProperty.PARTITION_PRUNING,
    )
    request = ExplainFormatRequest(
        analyze=True,
        plan_mode=ExplainPlanMode.ACTUAL,
        tables=(ExplainTableFact(name="contract_table", partitioned=True, partition_count=2),),
        requested=requested,
    )
    answer = _answer(explain_format_dialect, request)
    reported = {report.name for report in answer.property_reports}
    missing = [property_.value for property_ in requested if property_.value not in reported]
    assert missing == [], (
        f"{type(explain_format_dialect).__name__} did not report requested " f"properties {missing}"
    )


def test_c9_analyze_may_change_the_answer_but_not_the_capabilities(
    explain_format_dialect,
):
    """An executed plan is a different question, answered under the same rules."""
    dialect = explain_format_dialect
    answers = (
        _answer(dialect, ExplainFormatRequest()),
        _answer(
            dialect,
            ExplainFormatRequest(analyze=True, plan_mode=ExplainPlanMode.ACTUAL),
        ),
    )
    for answer in answers:
        unsupported = [fmt for fmt in _named_formats(answer) if not _supports(dialect, fmt)]
        assert unsupported == [], (
            f"the analyze answer named {[fmt.value for fmt in unsupported]} "
            f"without a true capability switch"
        )


def test_c10_version_matrix(explain_format_version_dialects):
    """Each dialect built at a historical version answers that version's matrix.

    A backend contributes ``(label, dialect, expected formats)`` entries. The
    empty default is an honest skip: a contract with no historical dialects
    cannot invent them, and the backend's own version tests own that matrix.
    """
    if not explain_format_version_dialects:
        pytest.skip(
            "no historical-version dialects were supplied; the backend's own "
            "version tests own the C10 matrix"
        )
    for label, dialect, expected in explain_format_version_dialects:
        expected = set(expected)
        available = set(_supported_formats(dialect))
        assert available == expected, (
            f"{label}: capability switches say {sorted(fmt.value for fmt in available)}, "
            f"the version matrix expects {sorted(fmt.value for fmt in expected)}"
        )
        for fmt in expected:
            answer = _answer(dialect, ExplainFormatRequest(preferred=fmt, strict=True))
            assert answer.format is fmt, (
                f"{label}: {fmt.value} is advertised at this version but a strict "
                f"preference for it answered {answer.format!r}"
            )
        for fmt in set(_FORMATS) - expected:
            answer = _answer(dialect, ExplainFormatRequest(preferred=fmt, strict=True))
            assert answer.status is SuggestionAnswerStatus.REFUSED, (
                f"{label}: {fmt.value} is not available at this version but a strict "
                f"preference was not refused"
            )


# ---------------------------------------------------------------------------
# Where the answer lives, and what it may not depend on
# ---------------------------------------------------------------------------


def test_the_method_lives_in_the_backend_suggestion_namespace(explain_format_dialect):
    """``suggest_explain_format`` belongs to ``impl/<backend>/suggestion``."""
    dialect = explain_format_dialect
    if not isinstance(dialect, ExplainFormatSuggestionSupport):
        pytest.skip("dialect has no EXPLAIN-format suggestion protocol")
    module = type(dialect).__module__
    parts = module.split(".")
    if "impl" not in parts or parts.index("impl") + 1 >= len(parts):
        pytest.fail(
            f"{type(dialect).__name__} is defined in {module!r}, which is not inside "
            f"a backend's ``impl.<name>`` package, so the suggestion has no fixed "
            f"address to check."
        )
    impl_package = ".".join(parts[: parts.index("impl") + 2])
    expected = f"{impl_package}.suggestion.explain_format_suggestion"
    actual = type(dialect).suggest_explain_format.__module__
    assert actual == expected, (
        f"{type(dialect).__name__}.suggest_explain_format is defined in {actual}, "
        f"not {expected}."
    )


def test_table_facts_only_change_the_reports(explain_format_dialect):
    """Partition facts feed property reports; they never move the format."""
    dialect = explain_format_dialect
    plain = _answer(dialect)
    with_tables = _answer(
        dialect,
        ExplainFormatRequest(
            tables=(ExplainTableFact(name="contract_table", partitioned=True, partition_count=2),)
        ),
    )
    assert (plain.status, plain.state, plain.format, plain.alternatives) == (
        with_tables.status,
        with_tables.state,
        with_tables.format,
        with_tables.alternatives,
    )
