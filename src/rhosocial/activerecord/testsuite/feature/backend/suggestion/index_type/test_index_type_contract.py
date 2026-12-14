# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/index_type/test_index_type_contract.py
"""Shared contract for the index-type suggestion.

Access-method names stay engine-open strings, but they are non-empty, unique
and normalised. A preference the dialect has is honoured; one it lacks is
refused under ``strict`` with a subset of its own catalogue as alternatives.
``published`` no longer exists -- no catalogue is a structural skip or an
absent answer with a reason.
"""

from rhosocial.activerecord.backend.suggestion import (
    IndexTypeProperty,
    IndexTypeRequest,
    IndexTypeResolution,
    IndexTypeSuggestion,
    IndexTypeVerdict,
    SuggestionAnswerStatus,
    resolve_index_types,
)
from rhosocial.activerecord.backend.suggestion.protocols import IndexTypeSuggestionSupport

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
    "types",
    "type",
    "alternatives",
    "reason",
    "property_reports",
)

_REQUEST = IndexTypeRequest(
    requested=(IndexTypeProperty.TYPES, IndexTypeProperty.USING_CLAUSE)
)


def _answer(dialect, request=_REQUEST):
    resolution = resolve_index_types(dialect, request)
    if not resolution.implemented:
        return None
    return resolution.answer


def test_c0_protocol_presence_drives_the_resolution(index_type_dialect):
    resolution = resolve_index_types(index_type_dialect, _REQUEST)
    assert isinstance(resolution, IndexTypeResolution)
    assert_resolution(
        index_type_dialect,
        IndexTypeSuggestionSupport,
        resolution,
        IndexTypeSuggestion,
    )


def test_c1_the_answer_is_one_frozen_value(index_type_dialect):
    answer = _answer(index_type_dialect)
    if answer is None:
        return
    assert_frozen_value(answer)
    assert fields_of(answer) == _ANSWER_FIELDS
    assert_shared_vocabulary(answer)
    assert "published" not in fields_of(answer)


def test_c2_the_catalogue_is_normalised(index_type_dialect):
    answer = _answer(index_type_dialect)
    if answer is None:
        return
    assert all(isinstance(name, str) and name for name in answer.types)
    assert all(name == name.upper() for name in answer.types)
    assert len(set(answer.types)) == len(answer.types)
    assert len(set(name.lower() for name in answer.types)) == len(answer.types)


def test_c3_the_value_and_alternatives_are_consistent(index_type_dialect):
    answer = _answer(index_type_dialect)
    if answer is None:
        return
    if answer.state is not None and answer.type is not None:
        assert answer.type in answer.types
    assert_refusal_shape(answer, str)
    if answer.status is SuggestionAnswerStatus.REFUSED:
        assert answer.type is None
        assert all(name in answer.types for name in answer.alternatives)


def test_c4_verdict_is_typed(index_type_dialect):
    answer = _answer(index_type_dialect)
    if answer is None:
        return
    for name in answer.types:
        assert answer.verdict(name) is IndexTypeVerdict.LISTED
    assert answer.verdict("definitely-not-an-index-type") is (
        IndexTypeVerdict.UNLISTED if answer.types else IndexTypeVerdict.ABSENT
    )


def test_c5_an_available_preference_is_honoured(index_type_dialect):
    answer = _answer(index_type_dialect)
    if answer is None:
        return
    for name in answer.types:
        narrowed = _answer(
            index_type_dialect, IndexTypeRequest(preferred=name, strict=True)
        )
        assert narrowed.type == name


def test_c6_a_strict_unavailable_preference_is_refused(index_type_dialect):
    answer = _answer(index_type_dialect)
    if answer is None:
        return
    narrowed = _answer(
        index_type_dialect,
        IndexTypeRequest(preferred="definitely-not-an-index-type", strict=True),
    )
    assert narrowed.status is SuggestionAnswerStatus.REFUSED
    assert narrowed.alternatives
    assert narrowed.reason


def test_c7_a_lenient_downgrade_leaves_a_trace(index_type_dialect):
    answer = _answer(index_type_dialect)
    if answer is None:
        return
    narrowed = _answer(
        index_type_dialect,
        IndexTypeRequest(
            preferred="definitely-not-an-index-type",
            strict=False,
            requested=(IndexTypeProperty.TYPES,),
        ),
    )
    if narrowed.status is SuggestionAnswerStatus.SATISFIED and narrowed.type is None:
        report = {item.name: item for item in narrowed.property_reports}.get(
            IndexTypeProperty.TYPES.value
        )
        assert report is not None
        assert report.honoured is False


def test_c8_reports_cover_the_request(index_type_dialect):
    answer = _answer(index_type_dialect)
    if answer is None:
        return
    names = {report.name for report in answer.property_reports}
    assert names == {item.value for item in _REQUEST.requested}
