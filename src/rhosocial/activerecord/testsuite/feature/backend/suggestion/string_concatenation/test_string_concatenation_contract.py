# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/string_concatenation/test_string_concatenation_contract.py
"""Shared contract for the string-concatenation suggestion.

The answer names a closed mechanism (operator or function); a function answer
also names a non-empty function that the dialect's function catalogue
contains. A preference the dialect cannot honour is either refused
(``strict=True``) or downgraded with an ``honoured=False`` report.
"""

import pytest
from rhosocial.activerecord.backend.expression import StringColumn
from rhosocial.activerecord.backend.expression.functions import concat_op
from rhosocial.activerecord.backend.suggestion import (
    ConcatenationMechanism,
    ConcatenationProperty,
    FunctionRequest,
    StringConcatenationRequest,
    StringConcatenationResolution,
    StringConcatenationSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    resolve_functions,
    resolve_string_concatenation,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    StringConcatenationSuggestionSupport,
)

from ..contracts import (
    assert_frozen_value,
    assert_refusal_shape,
    assert_resolution,
    assert_shared_vocabulary,
    fields_of,
)

_ANSWER_FIELDS = (
    "status",
    "state",
    "mechanism",
    "function",
    "alternatives",
    "reason",
    "property_reports",
)

_REQUEST = StringConcatenationRequest(
    operand_count=2,
    requested=(
        ConcatenationProperty.MECHANISM,
        ConcatenationProperty.FUNCTION_NAME,
        ConcatenationProperty.CATALOGUE_MEMBERSHIP,
        ConcatenationProperty.OPERAND_COUNT,
    ),
)


def _resolution(dialect):
    return resolve_string_concatenation(dialect, _REQUEST)


def _answer(dialect):
    resolution = _resolution(dialect)
    if not resolution.implemented:
        return None
    return resolution.answer


def _catalogue(dialect):
    resolution = resolve_functions(dialect, FunctionRequest())
    if not resolution.implemented:
        return None
    return resolution.answer.functions


def test_c0_protocol_presence_drives_the_resolution(string_concatenation_dialect):
    resolution = _resolution(string_concatenation_dialect)
    assert isinstance(resolution, StringConcatenationResolution)
    assert_resolution(
        string_concatenation_dialect,
        StringConcatenationSuggestionSupport,
        resolution,
        StringConcatenationSuggestion,
    )


def test_c1_the_answer_is_one_frozen_value(string_concatenation_dialect):
    answer = _answer(string_concatenation_dialect)
    if answer is None:
        return
    assert_frozen_value(answer)
    assert fields_of(answer) == _ANSWER_FIELDS
    assert_shared_vocabulary(answer)


def test_c2_the_mechanism_vocabulary_is_closed(string_concatenation_dialect):
    answer = _answer(string_concatenation_dialect)
    if answer is None:
        return
    assert answer.mechanism is None or isinstance(
        answer.mechanism, ConcatenationMechanism
    )
    for alternative in answer.alternatives:
        assert isinstance(alternative, ConcatenationMechanism)


def test_c3_a_function_answer_is_in_the_catalogue(string_concatenation_dialect):
    dialect = string_concatenation_dialect
    answer = _answer(dialect)
    if answer is None:
        return
    if answer.mechanism is ConcatenationMechanism.FUNCTION:
        assert isinstance(answer.function, str) and answer.function
        catalogue = _catalogue(dialect)
        if catalogue is not None:
            lowered = {name.lower() for name in catalogue}
            assert answer.function.lower() in lowered, (
                f"{answer.function!r} is not in the dialect's function catalogue"
            )
    if answer.mechanism is ConcatenationMechanism.OPERATOR:
        assert answer.function is None


def test_c4_a_refusal_is_explicit(string_concatenation_dialect):
    answer = _answer(string_concatenation_dialect)
    if answer is None:
        return
    assert_refusal_shape(answer, ConcatenationMechanism)
    if answer.status is SuggestionAnswerStatus.REFUSED:
        assert answer.mechanism is None


def test_c5_an_available_preference_is_honoured(string_concatenation_dialect):
    dialect = string_concatenation_dialect
    base = _answer(dialect)
    if base is None or base.mechanism is None:
        return
    answer = resolve_string_concatenation(
        dialect,
        StringConcatenationRequest(preferred=base.mechanism, strict=True),
    ).answer
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.mechanism is base.mechanism


def test_c6_a_strict_unavailable_preference_is_refused(string_concatenation_dialect):
    dialect = string_concatenation_dialect
    base = _answer(dialect)
    if base is None or base.mechanism is None:
        return
    unavailable = [
        mechanism for mechanism in ConcatenationMechanism if mechanism is not base.mechanism
    ]
    for mechanism in unavailable:
        answer = resolve_string_concatenation(
            dialect,
            StringConcatenationRequest(preferred=mechanism, strict=True),
        ).answer
        if answer.status is SuggestionAnswerStatus.REFUSED:
            assert answer.state is SuggestionValueState.ABSENT
            assert answer.alternatives
            assert answer.reason


def test_c7_a_lenient_downgrade_leaves_a_trace(string_concatenation_dialect):
    dialect = string_concatenation_dialect
    base = _answer(dialect)
    if base is None or base.mechanism is None:
        return
    unavailable = [
        mechanism for mechanism in ConcatenationMechanism if mechanism is not base.mechanism
    ]
    for mechanism in unavailable:
        answer = resolve_string_concatenation(
            dialect,
            StringConcatenationRequest(
                preferred=mechanism,
                strict=False,
                requested=(ConcatenationProperty.MECHANISM,),
            ),
        ).answer
        if answer.status is SuggestionAnswerStatus.SATISFIED and answer.mechanism is not mechanism:
            report = {item.name: item for item in answer.property_reports}.get(
                ConcatenationProperty.MECHANISM.value
            )
            assert report is not None
            assert report.honoured is False


def test_c8_reports_cover_the_request(string_concatenation_dialect):
    answer = _answer(string_concatenation_dialect)
    if answer is None:
        return
    names = {report.name for report in answer.property_reports}
    assert names == {item.value for item in _REQUEST.requested}


def _build_concat_op(dialect, columns):
    return concat_op(dialect, *columns)


def _build_string_concat(dialect, columns):
    return columns[0].concat(*columns[1:])


@pytest.mark.parametrize(
    "build",
    [_build_concat_op, _build_string_concat],
    ids=["concat_op", "string_concat"],
)
def test_c9_the_chain_asks_once_with_the_total_operand_count(
    string_concatenation_dialect, monkeypatch, build
):
    dialect = string_concatenation_dialect
    requests = []
    original = type(dialect).suggest_string_concatenation

    def recording(self, request):
        requests.append(request)
        return original(self, request)

    monkeypatch.setattr(type(dialect), "suggest_string_concatenation", recording)
    columns = tuple(StringColumn(dialect, name, table="t") for name in ("a", "b", "c"))

    build(dialect, columns).to_sql()

    assert [request.operand_count for request in requests] == [3]
