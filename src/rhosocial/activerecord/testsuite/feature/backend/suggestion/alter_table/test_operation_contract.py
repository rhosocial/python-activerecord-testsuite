# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/alter_table/test_operation_contract.py
"""The per-operation ALTER shape contract (C0-C2, C4).

One operation, one request class, one protocol, one method, one value class.
The schema is named by convention from :class:`AlterTableOperation`, so this
module also pins the naming: ``add_column`` is ``AlterAddColumnRequest`` /
``AlterAddColumnSuggestionSupport`` / ``suggest_alter_add_column`` /
``AlterAddColumnSuggestion``. A backend that invents a differently named class
fails here, and so does one that adds a field to a shared value.
"""

import dataclasses
from ..signatures import signature_of

import pytest

from rhosocial.activerecord.backend.suggestion import (
    AlterAddColumnSuggestion,
    AlterRequestBase,
    AlterStep,
    AlterStepRole,
    AlterSuggestionBase,
    AlterTableOperation,
    AlterTableProperty,
    ChangePointFallback,
    CreateTableRequest,
    FailurePolicy,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableAdvisory,
    definitions,
    protocols as suggestion_protocols,
    resolve_alter_suggestion,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    AlterAddColumnSuggestionSupport,
)

_OPERATIONS = list(AlterTableOperation)

#: The exact serialized fields of every per-operation ALTER value.
VALUE_FIELDS = (
    "status",
    "state",
    "steps",
    "alternatives",
    "fallbacks",
    "reason",
    "property_reports",
    "failure_policy",
    "advisories",
    "requires_data",
    "rebuild",
)

#: Facts an operation needs before its request is semantically complete.
_REQUIRED = {
    AlterTableOperation.DROP_COLUMN: {"name": "legacy"},
    AlterTableOperation.RENAME_COLUMN: {"name": "legacy", "new_name": "current"},
    AlterTableOperation.MODIFY_COLUMN: {"name": "amount"},
    AlterTableOperation.REORDER_COLUMN: {"name": "amount"},
    AlterTableOperation.DROP_INDEX: {"name": "ix_amount"},
    AlterTableOperation.RENAME_INDEX: {"name": "ix_amount", "new_name": "ix_value"},
    AlterTableOperation.RENAME_CONSTRAINT: {"name": "uq_amount", "new_name": "uq_value"},
    AlterTableOperation.DROP_SEQUENCE: {"name": "amount_seq"},
    AlterTableOperation.ALTER_SEQUENCE: {"name": "amount_seq"},
    AlterTableOperation.RENAME_TABLE: {"new_name": "orders_v2"},
}


def _camel(operation):
    return "".join(part.capitalize() for part in operation.value.split("_"))


def _names(operation):
    stem = "Alter" + _camel(operation)
    return (
        stem + "Request",
        stem + "SuggestionSupport",
        "suggest_alter_" + operation.value,
        stem + "Suggestion",
    )


def _schema(operation):
    request_name, protocol_name, method_name, value_name = _names(operation)
    for namespace, name in (
        (vars(definitions), request_name),
        (vars(suggestion_protocols), protocol_name),
        (vars(definitions), value_name),
    ):
        assert name in namespace, f"{name} is missing from the shared schema"
    return (
        vars(definitions)[request_name],
        vars(suggestion_protocols)[protocol_name],
        method_name,
        vars(definitions)[value_name],
    )


def _request(operation):
    request_class, _, _, _ = _schema(operation)
    return request_class(**_REQUIRED.get(operation, {}))


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_c0_the_operation_has_one_request_protocol_method_and_value(operation):
    request_class, protocol, method_name, value_class = _schema(operation)
    methods = [name for name in vars(protocol) if not name.startswith("_")]
    assert methods == [method_name]
    signature = signature_of(vars(protocol)[method_name])
    parameters = list(signature.parameters.values())
    assert [parameter.name for parameter in parameters] == ["self", "request"]
    assert parameters[1].annotation is request_class
    assert signature.return_annotation is value_class
    assert issubclass(value_class, AlterSuggestionBase)
    assert issubclass(request_class, AlterRequestBase)


def test_c0_the_request_classes_cover_every_operation_once():
    by_operation = {cls.OPERATION: cls for cls in AlterRequestBase.__subclasses__()}
    assert set(by_operation) == set(AlterTableOperation)
    assert len(set(by_operation.values())) == len(AlterTableOperation)


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_c0_the_operation_is_the_class_identity(operation):
    request = _request(operation)
    assert request.operation is operation
    assert type(request).OPERATION is operation


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_c1_the_value_is_frozen_with_the_canonical_fields(operation):
    _, _, _, value_class = _schema(operation)
    assert dataclasses.is_dataclass(value_class)
    assert value_class.__dataclass_params__.frozen
    assert tuple(field.name for field in dataclasses.fields(value_class)) == VALUE_FIELDS
    assert isinstance(vars(AlterSuggestionBase)["statements"], property)


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_c2_the_value_invariants_are_enforced(operation):
    _, _, _, value_class = _schema(operation)
    chain = (AlterStep(AlterStepRole.ADD_COLUMN, statement=object()),)
    answer = value_class(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.VALUED,
        steps=chain,
    )
    assert answer.statements == (chain[0].statement,)
    value_class(status=SuggestionAnswerStatus.SATISFIED, state=SuggestionValueState.ABSENT)
    value_class(
        status=SuggestionAnswerStatus.REFUSED,
        state=SuggestionValueState.ABSENT,
        alternatives=(AlterTableOperation.DROP_COLUMN,),
        reason="the column cannot be changed in place",
    )
    value_class(
        status=SuggestionAnswerStatus.REFUSED,
        state=SuggestionValueState.ABSENT,
        fallbacks=(ChangePointFallback.MIGRATION,),
        reason="take the change outside ALTER",
    )
    with pytest.raises(ValueError):
        value_class(status=SuggestionAnswerStatus.SATISFIED, state=SuggestionValueState.VALUED)
    with pytest.raises(ValueError):
        value_class(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            steps=(AlterStep(AlterStepRole.ADD_COLUMN),),
        )
    with pytest.raises(ValueError):
        value_class(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.ABSENT,
            steps=chain,
        )
    with pytest.raises(ValueError):
        value_class(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.ABSENT,
            reason="no alternative named",
        )
    with pytest.raises(ValueError):
        value_class(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.ABSENT,
            alternatives=(AlterTableOperation.DROP_COLUMN,),
        )


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_c2_the_vocabularies_are_normalised(operation):
    _, _, _, value_class = _schema(operation)
    answer = value_class(
        status="satisfied",
        state="absent",
        alternatives=("drop_column",),
        fallbacks=("migration",),
        failure_policy="stop_and_report",
        advisories=("non_transactional_chain",),
    )
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives == (AlterTableOperation.DROP_COLUMN,)
    assert answer.fallbacks == (ChangePointFallback.MIGRATION,)
    assert answer.failure_policy is FailurePolicy.STOP_AND_REPORT
    assert answer.advisories == (TableAdvisory.NON_TRANSACTIONAL_CHAIN,)


@pytest.mark.parametrize("operation", _OPERATIONS, ids=lambda op: op.value)
def test_the_request_defaults_to_its_operation_report_set(operation):
    request = _request(operation)
    assert request.requested
    assert set(request.requested) <= set(type(request).PROPERTIES)
    narrowed = type(request)(
        requested=(AlterTableProperty.TRANSACTIONAL,), **_REQUIRED.get(operation, {})
    )
    assert narrowed.requested == (AlterTableProperty.TRANSACTIONAL,)
    with pytest.raises(ValueError):
        type(request)(requested=("not_a_property",), **_REQUIRED.get(operation, {}))
    with pytest.raises(TypeError):
        type(request)(table="orders", **_REQUIRED.get(operation, {}))


class _AddColumnDialect:
    """A dialect that implements only the add-column decision point."""

    def suggest_alter_add_column(self, request):
        return AlterAddColumnSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.ABSENT,
        )


class _WrongAnswerDialect:
    """A dialect that answers add-column with another operation's value."""

    def suggest_alter_add_column(self, request):
        from rhosocial.activerecord.backend.suggestion import AlterDropColumnSuggestion

        return AlterDropColumnSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.ABSENT,
        )


def _add_column_request():
    request_class, _, _, _ = _schema(AlterTableOperation.ADD_COLUMN)
    return request_class()


def _drop_column_request():
    request_class, _, _, _ = _schema(AlterTableOperation.DROP_COLUMN)
    return request_class(name="legacy")


def test_c4_resolution_is_structural():
    dialect = _AddColumnDialect()
    assert isinstance(dialect, AlterAddColumnSuggestionSupport)
    implemented = resolve_alter_suggestion(dialect, _add_column_request())
    assert implemented.implemented is True
    assert isinstance(implemented.answer, AlterAddColumnSuggestion)

    skipped = resolve_alter_suggestion(dialect, _drop_column_request())
    assert skipped.implemented is False
    assert skipped.answer is None

    with pytest.raises(TypeError):
        resolve_alter_suggestion(_WrongAnswerDialect(), _add_column_request())
    with pytest.raises(TypeError):
        resolve_alter_suggestion(dialect, CreateTableRequest())
    with pytest.raises(TypeError):
        resolve_alter_suggestion(dialect, "not a request")
