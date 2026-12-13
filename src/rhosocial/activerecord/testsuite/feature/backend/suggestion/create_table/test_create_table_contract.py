# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/create_table/test_create_table_contract.py
"""The shared CREATE TABLE suggestion contract (C0-C2, C4, C6).

These assertions are about the shared schema, not about one backend: a stub
dialect proves the resolution layer's two branches, and the request/value
classes are checked without any connection. The backend's own answer is
checked in ``test_create_table_answers.py``.
"""

import dataclasses
from ..signatures import signature_of

import pytest

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.impl.dummy.dialect import DummyDialect
from rhosocial.activerecord.backend.suggestion import (
    ChangePointFallback,
    CreateTableFallback,
    CreateTableProperty,
    CreateTableRequest,
    CreateTableSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableSuggestionResolution,
    resolve_table_suggestion,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    CreateTableSuggestionSupport,
)

#: Fields every lifecycle value must carry, in addition to its own chain.
REQUIRED_FIELDS = (
    "status",
    "state",
    "inline",
    "transactional_ddl",
    "failure_policy",
    "advisories",
    "alternatives",
    "reason",
    "property_reports",
)


class _StubDialect:
    """A dialect that implements no lifecycle protocol."""


class _CreateDialect:
    """A dialect that implements CREATE."""

    def suggest_create_table(self, request):
        return CreateTableSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.ABSENT,
        )


class _WrongAnswerDialect:
    """A dialect that answers CREATE with the DROP value."""

    def suggest_create_table(self, request):
        from rhosocial.activerecord.backend.suggestion import DropTableSuggestion

        return DropTableSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.ABSENT,
        )


def test_c0_the_protocol_has_one_method():
    method_name = "suggest_create_table"
    methods = [name for name in vars(CreateTableSuggestionSupport) if not name.startswith("_")]
    assert methods == [method_name]
    signature = signature_of(vars(CreateTableSuggestionSupport)[method_name])
    parameters = list(signature.parameters.values())
    assert [parameter.name for parameter in parameters] == ["self", "request"]
    assert parameters[1].annotation is CreateTableRequest
    assert signature.return_annotation is CreateTableSuggestion


def test_c1_the_value_is_frozen_and_the_chain_is_readable():
    assert dataclasses.is_dataclass(CreateTableSuggestion)
    assert CreateTableSuggestion.__dataclass_params__.frozen
    names = {field.name for field in dataclasses.fields(CreateTableSuggestion)}
    for name in REQUIRED_FIELDS:
        assert name in names
    assert isinstance(vars(CreateTableSuggestion)["step_statements"], property)
    assert isinstance(vars(CreateTableSuggestion)["step_roles"], property)
    assert isinstance(vars(CreateTableSuggestion)["is_actionable"], property)


def test_c2_the_value_invariants_are_enforced():
    CreateTableSuggestion(
        status=SuggestionAnswerStatus.SATISFIED, state=SuggestionValueState.ABSENT
    )
    CreateTableSuggestion(
        status=SuggestionAnswerStatus.SATISFIED, state=SuggestionValueState.ABSORBED
    )
    CreateTableSuggestion(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.VALUED,
        statements=(object(),),
    )
    CreateTableSuggestion(
        status=SuggestionAnswerStatus.REFUSED,
        state=SuggestionValueState.ABSENT,
        alternatives=(ChangePointFallback.MIGRATION,),
        reason="the engine has no route for this declaration",
    )
    with pytest.raises(ValueError):
        CreateTableSuggestion(
            status=SuggestionAnswerStatus.SATISFIED, state=SuggestionValueState.VALUED
        )
    with pytest.raises(ValueError):
        CreateTableSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.ABSENT,
            statements=(object(),),
        )
    with pytest.raises(ValueError):
        CreateTableSuggestion(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.ABSENT,
            reason="no alternative named",
        )
    with pytest.raises(ValueError):
        CreateTableSuggestion(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.ABSENT,
            alternatives=(ChangePointFallback.MIGRATION,),
        )


def test_c2_the_alternatives_are_a_typed_closed_vocabulary():
    create = CreateTableSuggestion(
        status=SuggestionAnswerStatus.REFUSED,
        state=SuggestionValueState.ABSENT,
        alternatives=("split_layout", "supply_declaration"),
        reason="the declaration cannot be inlined",
    )
    assert create.alternatives == (
        CreateTableFallback.SPLIT_LAYOUT,
        ChangePointFallback.SUPPLY_DECLARATION,
    )
    with pytest.raises(ValueError):
        CreateTableSuggestion(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.ABSENT,
            alternatives=("not_a_route",),
            reason="unknown alternative",
        )


def test_c4_resolution_is_structural():
    request = CreateTableRequest()
    missing = resolve_table_suggestion(_StubDialect(), request)
    assert missing.implemented is False
    assert missing.answer is None

    present = resolve_table_suggestion(_CreateDialect(), request)
    assert present.implemented is True
    assert isinstance(present.answer, CreateTableSuggestion)

    with pytest.raises(TypeError):
        resolve_table_suggestion(_WrongAnswerDialect(), request)
    with pytest.raises(TypeError):
        resolve_table_suggestion(_StubDialect(), "not a request")


def test_c4_a_resolution_keeps_structure_and_answer_apart():
    with pytest.raises(ValueError):
        TableSuggestionResolution(implemented=True)
    with pytest.raises(ValueError):
        TableSuggestionResolution(implemented=False, answer=object())


def test_c6_the_request_carries_facts_and_normalises_properties():
    request = CreateTableRequest(
        table=Table(DummyDialect(), "orders"),
        requested=(CreateTableProperty.COLUMNS,),
    )
    assert request.requested == (CreateTableProperty.COLUMNS,)
    with pytest.raises(ValueError):
        CreateTableRequest(requested=("not_a_property",))
    with pytest.raises(TypeError):
        CreateTableRequest(table="orders")
