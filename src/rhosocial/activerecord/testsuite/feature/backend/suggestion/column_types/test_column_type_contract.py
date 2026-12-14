# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/column_types/test_column_type_contract.py
"""Shared contract for the column-type suggestion.

Every framework-modelled key is answered by an entry. An entry is either
valued with a column class or refused with a typed fallback and a reason; a
bare ``None`` is no longer a legal answer. Narrowing the request to one key
makes the outer value mirror that entry.
"""

from rhosocial.activerecord.backend.suggestion import (
    ColumnTypeEntry,
    ColumnTypeRequest,
    ColumnTypeSuggestion,
    SpecificColumnTypeRequest,
    SpecificColumnTypeSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TypeFallback,
    resolve_column_types,
    resolve_specific_column_types,
)
from rhosocial.activerecord.backend.suggestion.protocols import ColumnTypeSuggestionSupport
from rhosocial.activerecord.base.framework_types import FRAMEWORK_PYTHON_TYPES

from ..contracts import (
    assert_frozen_value,
    assert_resolution,
    assert_shared_vocabulary,
    fields_of,
)

_ANSWER_FIELDS = (
    "status",
    "state",
    "table",
    "alternatives",
    "reason",
    "property_reports",
)


def _resolution(dialect, request=None):
    return resolve_column_types(
        dialect, ColumnTypeRequest() if request is None else request
    )


def _answer(dialect, request=None):
    resolution = _resolution(dialect, request)
    if not resolution.implemented:
        return None
    return resolution.answer


def test_c0_protocol_presence_drives_the_resolution(column_types_dialect):
    resolution = _resolution(column_types_dialect)
    assert_resolution(
        column_types_dialect,
        ColumnTypeSuggestionSupport,
        resolution,
        ColumnTypeSuggestion,
    )


def test_c1_the_answer_is_one_frozen_value(column_types_dialect):
    answer = _answer(column_types_dialect)
    if answer is None:
        return
    assert_frozen_value(answer)
    assert fields_of(answer) == _ANSWER_FIELDS
    assert_shared_vocabulary(answer)
    assert "published" not in fields_of(answer)


def test_c2_every_framework_key_is_answered(column_types_dialect):
    answer = _answer(column_types_dialect)
    if answer is None:
        return
    missing = [item for item in FRAMEWORK_PYTHON_TYPES if item not in answer.table]
    assert missing == [], (
        f"{type(column_types_dialect).__name__} does not answer for {missing!r}"
    )


def test_c3_an_entry_is_valued_or_explicitly_refused(column_types_dialect):
    answer = _answer(column_types_dialect)
    if answer is None:
        return
    for key, entry in answer.table.items():
        assert isinstance(entry, ColumnTypeEntry), key
        if entry.value is None:
            assert entry.status is SuggestionAnswerStatus.REFUSED, key
            assert entry.state is SuggestionValueState.ABSENT, key
            assert entry.alternatives, key
            assert entry.reason, key
            for alternative in entry.alternatives:
                assert isinstance(alternative, TypeFallback)
        else:
            assert entry.status is SuggestionAnswerStatus.SATISFIED, key
            assert entry.state is SuggestionValueState.VALUED, key
            assert isinstance(entry.value, type), key


def test_c4_narrowing_mirrors_the_entry(column_types_dialect):
    full = _answer(column_types_dialect)
    if full is None:
        return
    for key in list(full.table)[:3]:
        narrowed = _answer(column_types_dialect, ColumnTypeRequest(python_type=key))
        assert set(narrowed.table) == {key}
        entry = full.table[key]
        assert (narrowed.status, narrowed.state) == (entry.status, entry.state)
        if entry.status is SuggestionAnswerStatus.REFUSED:
            assert narrowed.alternatives == entry.alternatives
            assert narrowed.reason == entry.reason


def test_c5_the_table_is_fresh_but_equal(column_types_dialect):
    first = _answer(column_types_dialect)
    second = _answer(column_types_dialect)
    if first is None:
        return
    assert first.table == second.table
    assert first.table is not second.table


def test_c6_the_specific_table_is_disjoint_and_typed(column_types_dialect):
    resolution = resolve_specific_column_types(
        column_types_dialect, SpecificColumnTypeRequest()
    )
    assert_resolution(
        column_types_dialect,
        ColumnTypeSuggestionSupport,
        resolution,
        SpecificColumnTypeSuggestion,
    )
    if not resolution.implemented:
        return
    answer = resolution.answer
    assert set(answer.table).isdisjoint(set(FRAMEWORK_PYTHON_TYPES))
    for entry in answer.table.values():
        assert isinstance(entry, ColumnTypeEntry)
        assert entry.value is not None
