# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/data_adapters/test_data_adapter_contract.py
"""Shared contract for the data-adapter suggestion.

The table is sparse: a key absent means the driver binds that value natively.
A key present but unadaptable is an explicit refusal entry, never the same
absence as pass-through. Every entry is either a typed ``(adapter, driver
type)`` pair or a refusal with a fallback and a reason.
"""

from rhosocial.activerecord.backend.suggestion import (
    DataAdapterEntry,
    DataAdapterRequest,
    DataAdapterSuggestion,
    SpecificDataAdapterRequest,
    SpecificDataAdapterSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TypeFallback,
    resolve_data_adapters,
    resolve_specific_data_adapters,
)
from rhosocial.activerecord.backend.suggestion.protocols import DataAdapterSuggestionSupport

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
    return resolve_data_adapters(
        dialect, DataAdapterRequest() if request is None else request
    )


def test_c0_protocol_presence_drives_the_resolution(data_adapters_backend):
    resolution = _resolution(data_adapters_backend)
    assert_resolution(
        data_adapters_backend,
        DataAdapterSuggestionSupport,
        resolution,
        DataAdapterSuggestion,
    )


def test_c1_the_answer_is_one_frozen_value(data_adapters_backend):
    resolution = _resolution(data_adapters_backend)
    if not resolution.implemented:
        return
    answer = resolution.answer
    assert_frozen_value(answer)
    assert fields_of(answer) == _ANSWER_FIELDS
    assert_shared_vocabulary(answer)
    assert "published" not in fields_of(answer)


def test_c2_the_table_is_sparse_and_typed(data_adapters_backend):
    """Native types are absent; a present key is a real pair or a refusal."""
    resolution = _resolution(data_adapters_backend)
    if not resolution.implemented:
        return
    table = resolution.answer.table
    for key, entry in table.items():
        assert isinstance(entry, DataAdapterEntry), key
        if entry.value is None:
            assert entry.status is SuggestionAnswerStatus.REFUSED
            assert entry.state is SuggestionValueState.ABSENT
            assert entry.alternatives
            assert entry.reason
            for alternative in entry.alternatives:
                assert isinstance(alternative, TypeFallback)
        else:
            adapter, driver_type = entry.value
            assert adapter is not None
            assert isinstance(driver_type, type)


def test_c3_the_table_is_fresh_per_call(data_adapters_backend):
    first = _resolution(data_adapters_backend)
    if not first.implemented:
        return
    second = _resolution(data_adapters_backend)
    assert first.answer.table == second.answer.table
    assert first.answer.table is not second.answer.table


def test_c4_narrowing_mirrors_the_entry(data_adapters_backend):
    resolution = _resolution(data_adapters_backend)
    if not resolution.implemented:
        return
    for key in list(resolution.answer.table)[:3]:
        narrowed = _resolution(
            data_adapters_backend, DataAdapterRequest(python_type=key)
        ).answer
        assert set(narrowed.table) == {key}
        entry = resolution.answer.table[key]
        assert (narrowed.status, narrowed.state) == (entry.status, entry.state)


def test_c5_the_specific_table_is_typed(data_adapters_backend):
    resolution = resolve_specific_data_adapters(
        data_adapters_backend, SpecificDataAdapterRequest()
    )
    assert_resolution(
        data_adapters_backend,
        DataAdapterSuggestionSupport,
        resolution,
        SpecificDataAdapterSuggestion,
    )
    if not resolution.implemented:
        return
    for entry in resolution.answer.table.values():
        assert isinstance(entry, DataAdapterEntry)
