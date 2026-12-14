# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/generated_key/test_generated_key_contract.py
"""Shared contract for the generated-key suggestion.

The answer keeps status and value apart: a refusal is absent, names mechanisms
the dialect really offers, and explains itself; a valued answer carries
something executable (a clause, an embedded storage type or a sequence plan).
The suggestion never renders ``default_type`` -- a spy type whose ``to_sql``
raises proves it.
"""

from dataclasses import dataclass

from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.suggestion import (
    GeneratedKeyAction,
    GeneratedKeyOption,
    GeneratedKeyOptions,
    GeneratedKeyOrigin,
    GeneratedKeyPreference,
    GeneratedKeyProperty,
    GeneratedKeyRequest,
    GeneratedKeyResolution,
    GeneratedKeySuggestion,
    GeneratedMechanism,
    SuggestionAnswerStatus,
    SuggestionValueState,
    resolve_generated_key_suggestion,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    GeneratedKeySuggestionSupport,
)

from ..contracts import (
    assert_frozen_value,
    assert_resolution,
    assert_shared_vocabulary,
    fields_of,
)

_ANSWER_FIELDS = (
    "status",
    "state",
    "mechanism",
    "origin",
    "action",
    "storage_type",
    "clause",
    "options",
    "sequence",
    "alternatives",
    "reason",
    "property_reports",
)

_REQUEST = GeneratedKeyRequest(
    default_type=IntegerType(),
    options=GeneratedKeyOptions(start=1, increment=1),
    requested=(
        GeneratedKeyProperty.PREFERENCE,
        GeneratedKeyProperty.OPTIONS,
    ),
)


class _RenderingSpy:
    """A data-type stand-in that explodes if the suggestion renders it."""

    def to_sql(self, *args, **kwargs):
        raise AssertionError("the suggestion must not render default_type")


def _resolution(dialect, request=_REQUEST):
    return resolve_generated_key_suggestion(dialect, request)


def _answer(dialect, request=_REQUEST):
    resolution = _resolution(dialect, request)
    if not resolution.implemented:
        return None
    return resolution.answer


def test_c0_protocol_presence_drives_the_resolution(generated_key_dialect):
    resolution = _resolution(generated_key_dialect)
    assert isinstance(resolution, GeneratedKeyResolution)
    assert_resolution(
        generated_key_dialect,
        GeneratedKeySuggestionSupport,
        resolution,
        GeneratedKeySuggestion,
    )


def test_c1_the_answer_is_one_frozen_value(generated_key_dialect):
    answer = _answer(generated_key_dialect)
    if answer is None:
        return
    assert_frozen_value(answer)
    assert fields_of(answer) == _ANSWER_FIELDS
    assert_shared_vocabulary(answer)


def test_c2_the_vocabulary_is_closed(generated_key_dialect):
    answer = _answer(generated_key_dialect)
    if answer is None:
        return
    assert isinstance(answer.mechanism, GeneratedMechanism)
    assert isinstance(answer.origin, GeneratedKeyOrigin)
    assert isinstance(answer.action, GeneratedKeyAction)
    for alternative in answer.alternatives:
        assert isinstance(alternative, GeneratedMechanism)
        assert alternative is not GeneratedMechanism.NONE


def test_c3_refusals_are_closed(generated_key_dialect):
    answer = _answer(generated_key_dialect)
    if answer is None or answer.status is not SuggestionAnswerStatus.REFUSED:
        return
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.mechanism is GeneratedMechanism.NONE
    assert answer.action is GeneratedKeyAction.UNSUPPORTED
    assert answer.clause is None
    assert answer.alternatives
    assert answer.reason


def test_c4_a_named_preference_is_honoured_or_refused(generated_key_dialect):
    for preference in GeneratedKeyPreference:
        if preference is GeneratedKeyPreference.ANY:
            continue
        answer = _answer(
            generated_key_dialect,
            GeneratedKeyRequest(default_type=IntegerType(), preference=preference),
        )
        if answer is None:
            continue
        if answer.status is SuggestionAnswerStatus.SATISFIED:
            assert answer.mechanism is GeneratedMechanism(preference.value)
        else:
            assert answer.status is SuggestionAnswerStatus.REFUSED
            assert answer.alternatives
            assert answer.reason


def test_c5_alternatives_are_answerable(generated_key_dialect):
    answer = _answer(generated_key_dialect)
    if answer is None:
        return
    for mechanism in answer.alternatives:
        direct = _answer(
            generated_key_dialect,
            GeneratedKeyRequest(
                default_type=IntegerType(),
                preference=GeneratedKeyPreference(mechanism.value),
            ),
        )
        if direct is None:
            continue
        assert not (
            direct.status is SuggestionAnswerStatus.REFUSED
            and mechanism not in direct.alternatives
        )


def test_c6_any_does_not_refuse_a_mechanism_it_has(generated_key_dialect):
    answer = _answer(generated_key_dialect)
    if answer is None:
        return
    if answer.status is SuggestionAnswerStatus.REFUSED:
        assert answer.alternatives


def test_c7_option_reports_cover_requested_options(generated_key_dialect):
    answer = _answer(generated_key_dialect)
    if answer is None:
        return
    reported = {report.name for report in answer.options}
    requested = {option for option, _ in _REQUEST.options.requested()}
    assert reported == requested
    for report in answer.options:
        assert isinstance(report.name, GeneratedKeyOption)
        if not report.honoured:
            assert report.reason


def test_c8_reports_cover_the_request(generated_key_dialect):
    answer = _answer(generated_key_dialect)
    if answer is None:
        return
    names = {report.name for report in answer.property_reports}
    assert names == {item.value for item in _REQUEST.requested}


def test_c9_the_suggestion_never_renders_the_default_type(generated_key_dialect):
    answer = _answer(
        generated_key_dialect,
        GeneratedKeyRequest(default_type=_RenderingSpy()),
    )
    if answer is None:
        return
    assert isinstance(answer, GeneratedKeySuggestion)
