# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/change_points/test_change_point_contract.py
"""Shared contract for the four migration change points.

One request class, one protocol, one method and one answer class per family.
The request carries facts only; the answer carries the ordered chain and the
shared status/state vocabulary. A dialect without the family is a structural
skip in ``resolve_change_point`` -- never an ``absent`` answer.
"""

import dataclasses

import pytest

from rhosocial.activerecord.backend.suggestion import (
    ChangePointAnswerBase,
    ChangePointFallback,
    ChangePointSuggestionResolution,
    ColumnReorderRequest,
    ColumnReorderSuggestion,
    PartitionSchemeChangeRequest,
    PartitionSchemeChangeSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableConstraintChangeRequest,
    TableConstraintChangeSuggestion,
    TableIndexChangeRequest,
    TableIndexChangeSuggestion,
    resolve_change_point,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    ColumnReorderSuggestionSupport,
    PartitionSchemeChangeSuggestionSupport,
    TableConstraintChangeSuggestionSupport,
    TableIndexChangeSuggestionSupport,
)

_FAMILIES = (
    (ColumnReorderRequest, ColumnReorderSuggestion, ColumnReorderSuggestionSupport),
    (TableIndexChangeRequest, TableIndexChangeSuggestion, TableIndexChangeSuggestionSupport),
    (
        TableConstraintChangeRequest,
        TableConstraintChangeSuggestion,
        TableConstraintChangeSuggestionSupport,
    ),
    (
        PartitionSchemeChangeRequest,
        PartitionSchemeChangeSuggestion,
        PartitionSchemeChangeSuggestionSupport,
    ),
)

_ANSWER_FIELDS = (
    "status",
    "state",
    "operations",
    "alternatives",
    "reason",
    "property_reports",
)

_REQUEST_FIELDS = (
    "table_name",
    "requested",
)


def _ids():
    return [family[0].__name__ for family in _FAMILIES]


@pytest.mark.parametrize("request_class,answer_class,protocol", _FAMILIES, ids=_ids())
def test_c0_one_request_protocol_method_and_answer(
    request_class, answer_class, protocol
):
    methods = [name for name in vars(protocol) if not name.startswith("_")]
    assert len(methods) == 1
    name = methods[0]
    assert name.startswith("suggest_")
    assert request_class.__name__.endswith("Request")
    assert answer_class.__name__.endswith("Suggestion")
    assert request_class is not answer_class


@pytest.mark.parametrize("request_class,answer_class,protocol", _FAMILIES, ids=_ids())
def test_c1_request_and_answer_are_separate_frozen_values(
    request_class, answer_class, protocol
):
    assert dataclasses.is_dataclass(request_class)
    assert dataclasses.is_dataclass(answer_class)
    assert request_class.__dataclass_params__.frozen
    assert answer_class.__dataclass_params__.frozen
    request_fields = {field.name for field in dataclasses.fields(request_class)}
    answer_fields = {field.name for field in dataclasses.fields(answer_class)}
    for forbidden in ("operations", "alternatives", "reason", "property_reports", "status", "state"):
        assert forbidden not in request_fields, (
            f"{request_class.__name__} carries the answer field {forbidden!r}"
        )
    assert request_fields <= set(_REQUEST_FIELDS) | {
        "old_order",
        "new_order",
        "reordered_columns",
        "old_fields",
        "new_fields",
        "old_constraints",
        "new_constraints",
        "old_constraint_declarations",
        "new_constraint_declarations",
        "old_indexes",
        "new_indexes",
        "old_index_declarations",
        "new_index_declarations",
        "old_partition",
        "new_partition",
        "old_partition_declaration",
        "new_partition_declaration",
    }
    assert tuple(field.name for field in dataclasses.fields(answer_class)) == _ANSWER_FIELDS


@pytest.mark.parametrize("request_class,answer_class,protocol", _FAMILIES, ids=_ids())
def test_c2_protocol_presence_drives_the_resolution(
    change_point_dialect, request_class, answer_class, protocol
):
    request = request_class(table_name="contract_table")
    resolution = resolve_change_point(change_point_dialect, request)
    assert isinstance(resolution, ChangePointSuggestionResolution)
    implemented = isinstance(change_point_dialect, protocol)
    assert resolution.implemented is implemented
    if implemented:
        assert isinstance(resolution.answer, answer_class)
    else:
        assert resolution.answer is None


@pytest.mark.parametrize("request_class,answer_class,protocol", _FAMILIES, ids=_ids())
def test_c3_the_answer_uses_the_shared_vocabulary(
    change_point_dialect, request_class, answer_class, protocol
):
    resolution = resolve_change_point(
        change_point_dialect, request_class(table_name="contract_table")
    )
    if not resolution.implemented:
        return
    answer = resolution.answer
    assert isinstance(answer.status, SuggestionAnswerStatus)
    assert isinstance(answer.state, SuggestionValueState)
    assert answer.state is not SuggestionValueState.ABSORBED or not answer.operations
    if answer.state is SuggestionValueState.VALUED:
        assert answer.operations
        assert answer.status is SuggestionAnswerStatus.SATISFIED
    else:
        assert not answer.operations


@pytest.mark.parametrize("request_class,answer_class,protocol", _FAMILIES, ids=_ids())
def test_c4_a_refusal_is_explicit(
    change_point_dialect, request_class, answer_class, protocol
):
    resolution = resolve_change_point(
        change_point_dialect, request_class(table_name="contract_table")
    )
    if not resolution.implemented:
        return
    answer = resolution.answer
    if answer.status is not SuggestionAnswerStatus.REFUSED:
        return
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives
    assert answer.reason
    for alternative in answer.alternatives:
        assert isinstance(alternative, ChangePointFallback)


@pytest.mark.parametrize("request_class,answer_class,protocol", _FAMILIES, ids=_ids())
def test_c5_reports_cover_the_request(
    change_point_dialect, request_class, answer_class, protocol
):
    request = request_class(table_name="contract_table")
    resolution = resolve_change_point(change_point_dialect, request)
    if not resolution.implemented:
        return
    answer = resolution.answer
    assert answer.reports_cover(request.requested), (
        f"{type(change_point_dialect).__name__} reports "
        f"{[report.name for report in answer.property_reports]} for requested "
        f"{[item.value for item in request.requested]}"
    )


@pytest.mark.parametrize("request_class,answer_class,protocol", _FAMILIES, ids=_ids())
def test_c6_a_no_change_request_is_not_a_bare_refusal(
    change_point_dialect, request_class, answer_class, protocol
):
    """With no old/new facts there is nothing to refuse without an alternative."""
    request = request_class(table_name="contract_table")
    resolution = resolve_change_point(change_point_dialect, request)
    if not resolution.implemented:
        return
    answer = resolution.answer
    if answer.status is SuggestionAnswerStatus.REFUSED:
        assert answer.alternatives
        assert answer.reason


def test_c7_the_resolution_guards_its_two_fields():
    with pytest.raises(ValueError):
        ChangePointSuggestionResolution(implemented=True)
    with pytest.raises(ValueError):
        ChangePointSuggestionResolution(
            implemented=False,
            answer=ColumnReorderSuggestion(
                status=SuggestionAnswerStatus.SATISFIED,
                state=SuggestionValueState.ABSENT,
            ),
        )


def test_c8_the_request_rejects_an_undeclared_property():
    with pytest.raises(ValueError):
        ColumnReorderRequest(requested=("not_a_property",))
