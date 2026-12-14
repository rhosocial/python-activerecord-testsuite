# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/functions/test_function_catalogue_contract.py
"""Shared contract for the function-catalogue suggestion.

``functions`` is the supported set and stays a ``frozenset[str]``. Every name
the request asks about gets an entry; an entry that is absent explains itself,
and a refusal names alternatives and a reason. The ``no-protocol`` value state
no longer exists: a backend without a catalogue is a structural skip.
"""

from rhosocial.activerecord.backend.suggestion import (
    FunctionEntry,
    FunctionRequest,
    FunctionSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    resolve_functions,
)
from rhosocial.activerecord.backend.suggestion.protocols import FunctionSuggestionSupport

from ..contracts import (
    assert_frozen_value,
    assert_resolution,
    assert_shared_vocabulary,
    fields_of,
)

_ANSWER_FIELDS = (
    "functions",
    "status",
    "state",
    "entries",
    "alternatives",
    "reason",
    "property_reports",
)


def _resolution(dialect, request=None):
    return resolve_functions(
        dialect, FunctionRequest() if request is None else request
    )


def _answer(dialect, request=None):
    resolution = _resolution(dialect, request)
    if not resolution.implemented:
        return None
    return resolution.answer


def test_c0_protocol_presence_drives_the_resolution(functions_dialect):
    resolution = _resolution(functions_dialect)
    assert_resolution(
        functions_dialect, FunctionSuggestionSupport, resolution, FunctionSuggestion
    )


def test_c1_the_answer_is_one_frozen_value(functions_dialect):
    answer = _answer(functions_dialect)
    if answer is None:
        return
    assert_frozen_value(answer)
    assert fields_of(answer) == _ANSWER_FIELDS
    assert_shared_vocabulary(answer)
    assert "state" in fields_of(answer)
    assert "no-protocol" not in {
        member.value for member in SuggestionValueState
    }


def test_c2_the_supported_set_is_closed(functions_dialect):
    answer = _answer(functions_dialect)
    if answer is None:
        return
    assert isinstance(answer.functions, frozenset)
    assert all(isinstance(name, str) and name for name in answer.functions)
    assert "concat" in answer or answer.functions == frozenset()


def test_c3_every_named_function_has_an_entry(functions_dialect):
    catalogue = _answer(functions_dialect)
    if catalogue is None:
        return
    named = tuple(sorted(catalogue.functions))[:5] + ("definitely_not_a_function",)
    answer = _answer(functions_dialect, FunctionRequest(functions=named))
    assert set(answer.entries) == set(named)
    for name, entry in answer.entries.items():
        assert isinstance(entry, FunctionEntry)
        if name in answer.functions:
            assert entry.status is SuggestionAnswerStatus.SATISFIED
        if entry.status is SuggestionAnswerStatus.REFUSED:
            assert entry.state is SuggestionValueState.ABSENT
            assert entry.alternatives
            assert entry.reason


def test_c4_a_narrowed_refusal_mirrors_the_entry(functions_dialect):
    catalogue = _answer(functions_dialect)
    if catalogue is None:
        return
    answer = _answer(
        functions_dialect, FunctionRequest(functions=("definitely_not_a_function",))
    )
    entry = answer.entries["definitely_not_a_function"]
    if entry.status is SuggestionAnswerStatus.REFUSED:
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert answer.state is SuggestionValueState.ABSENT
        assert answer.alternatives == entry.alternatives
        assert answer.reason == entry.reason


def test_c5_the_catalogue_is_repeatable(functions_dialect):
    first = _answer(functions_dialect)
    second = _answer(functions_dialect)
    if first is None:
        return
    assert first.functions == second.functions
    assert first.functions is not second.functions
