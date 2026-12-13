# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/drop_table/test_drop_table_contract.py
"""The shared DROP TABLE suggestion contract (C0-C2, C4, C6).

These assertions are about the shared schema, not about one backend: a stub
dialect proves the resolution layer's two branches, and the request/value
classes are checked without any connection. The backend's own answer is
checked in ``test_drop_table_answers.py``.
"""

import dataclasses
from ..signatures import signature_of

import pytest

from rhosocial.activerecord.backend.suggestion import (
    ChangePointFallback,
    DropTableFallback,
    DropTableProperty,
    DropTableRequest,
    DropTableSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableSuggestionResolution,
    resolve_table_suggestion,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    DropTableSuggestionSupport,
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


class _DropDialect:
    """A dialect that implements DROP."""

    def suggest_drop_table(self, request):
        return DropTableSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.ABSENT,
        )


class _WrongAnswerDialect:
    """A dialect that answers DROP with the CREATE value."""

    def suggest_drop_table(self, request):
        from rhosocial.activerecord.backend.suggestion import CreateTableSuggestion

        return CreateTableSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.ABSENT,
        )


def test_c0_the_protocol_has_one_method():
    method_name = "suggest_drop_table"
    methods = [name for name in vars(DropTableSuggestionSupport) if not name.startswith("_")]
    assert methods == [method_name]
    signature = signature_of(vars(DropTableSuggestionSupport)[method_name])
    parameters = list(signature.parameters.values())
    assert [parameter.name for parameter in parameters] == ["self", "request"]
    assert parameters[1].annotation is DropTableRequest
    assert signature.return_annotation is DropTableSuggestion


def test_c1_the_value_is_frozen_and_the_chain_is_readable():
    assert dataclasses.is_dataclass(DropTableSuggestion)
    assert DropTableSuggestion.__dataclass_params__.frozen
    names = {field.name for field in dataclasses.fields(DropTableSuggestion)}
    for name in REQUIRED_FIELDS:
        assert name in names
    assert isinstance(vars(DropTableSuggestion)["step_statements"], property)
    assert isinstance(vars(DropTableSuggestion)["step_roles"], property)
    assert isinstance(vars(DropTableSuggestion)["is_actionable"], property)


def test_c2_the_value_invariants_are_enforced():
    DropTableSuggestion(status=SuggestionAnswerStatus.SATISFIED, state=SuggestionValueState.ABSENT)
    DropTableSuggestion(
        status=SuggestionAnswerStatus.SATISFIED, state=SuggestionValueState.ABSORBED
    )
    DropTableSuggestion(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.VALUED,
        statements=(object(),),
    )
    DropTableSuggestion(
        status=SuggestionAnswerStatus.REFUSED,
        state=SuggestionValueState.ABSENT,
        alternatives=(ChangePointFallback.MIGRATION,),
        reason="the engine has no route for this declaration",
    )
    with pytest.raises(ValueError):
        DropTableSuggestion(
            status=SuggestionAnswerStatus.SATISFIED, state=SuggestionValueState.VALUED
        )
    with pytest.raises(ValueError):
        DropTableSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.ABSENT,
            statements=(object(),),
        )
    with pytest.raises(ValueError):
        DropTableSuggestion(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.ABSENT,
            reason="no alternative named",
        )
    with pytest.raises(ValueError):
        DropTableSuggestion(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.ABSENT,
            alternatives=(ChangePointFallback.MIGRATION,),
        )


def test_c2_the_alternatives_are_a_typed_closed_vocabulary():
    drop = DropTableSuggestion(
        status=SuggestionAnswerStatus.REFUSED,
        state=SuggestionValueState.ABSENT,
        alternatives=("cascade", "supply_declaration"),
        reason="dependents remain",
    )
    assert drop.alternatives == (
        DropTableFallback.CASCADE,
        ChangePointFallback.SUPPLY_DECLARATION,
    )
    with pytest.raises(ValueError):
        DropTableSuggestion(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.ABSENT,
            alternatives=("not_a_route",),
            reason="unknown alternative",
        )


def test_c4_resolution_is_structural():
    request = DropTableRequest()
    missing = resolve_table_suggestion(_StubDialect(), request)
    assert missing.implemented is False
    assert missing.answer is None

    present = resolve_table_suggestion(_DropDialect(), request)
    assert present.implemented is True
    assert isinstance(present.answer, DropTableSuggestion)

    with pytest.raises(TypeError):
        resolve_table_suggestion(_WrongAnswerDialect(), request)
    with pytest.raises(TypeError):
        resolve_table_suggestion(_StubDialect(), "not a request")


def test_c4_a_resolution_keeps_structure_and_answer_apart():
    with pytest.raises(ValueError):
        TableSuggestionResolution(implemented=True)
    with pytest.raises(ValueError):
        TableSuggestionResolution(implemented=False, answer=object())


def test_c6_the_request_rejects_a_bare_name_and_exclusive_modifiers():
    with pytest.raises(TypeError):
        DropTableRequest(table="orders")
    with pytest.raises(ValueError):
        DropTableRequest(cascade=True, restrict=True)
    request = DropTableRequest(requested=(DropTableProperty.TABLE,))
    assert request.requested == (DropTableProperty.TABLE,)
