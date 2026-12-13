# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/alter_table/test_alter_table_suggestion_contract.py
"""The ALTER TABLE suggestion contract, exercised on every adapted dialect.

A backend either implements ``AlterTableSuggestionSupport`` or is structurally
skipped.  The answered plan must agree with the dialect's own transactional
capability, keep the drop-before-add order, and mark a required data route as
incomplete instead of silently dropping the rows.
"""

import pytest

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import ColumnDefinition
from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.suggestion import (
    AlterStepRole,
    AlterTableProperty,
    AlterTableRequest,
    ColumnChangeShape,
    FailurePolicy,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableAdvisory,
    TableObjectOperation,
    dialect_transactional_ddl,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    AlterTableSuggestionSupport,
)


def _table(ddl_dialect):
    return Table(ddl_dialect, "ar_alter_contract")


def test_alter_suggestion_plan_agrees_with_the_dialect(ddl_dialect):
    if not isinstance(ddl_dialect, AlterTableSuggestionSupport):
        pytest.skip("dialect has no ALTER TABLE suggestion protocol")

    request = AlterTableRequest(
        table=_table(ddl_dialect),
        columns=(
            ColumnChangeShape("legacy", TableObjectOperation.DROP),
            ColumnChangeShape(
                "code",
                TableObjectOperation.CREATE,
                new_declaration=ColumnDefinition(
                    ddl_dialect, "code", IntegerType(ddl_dialect)
                ),
            ),
        ),
        requested=(AlterTableProperty.COLUMNS,),
    )
    answer = ddl_dialect.suggest_alter_table(request)
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.VALUED
    assert answer.is_actionable
    assert answer.ordered
    assert answer.requires_data is False
    assert answer.reports_cover((AlterTableProperty.COLUMNS,))
    assert answer.statements
    roles = answer.step_roles
    assert AlterStepRole.DROP_COLUMN in roles
    assert AlterStepRole.ADD_COLUMN in roles
    assert roles.index(AlterStepRole.DROP_COLUMN) < roles.index(
        AlterStepRole.ADD_COLUMN
    )

    transactional = dialect_transactional_ddl(ddl_dialect)
    if transactional:
        assert answer.failure_policy is FailurePolicy.ATOMIC
    else:
        assert answer.failure_policy is not FailurePolicy.ATOMIC
        assert TableAdvisory.NON_TRANSACTIONAL_CHAIN in answer.advisories


def test_alter_suggestion_marks_a_backfill_as_incomplete(ddl_dialect):
    if not isinstance(ddl_dialect, AlterTableSuggestionSupport):
        pytest.skip("dialect has no ALTER TABLE suggestion protocol")

    request = AlterTableRequest(
        table=_table(ddl_dialect),
        columns=(
            ColumnChangeShape(
                "code",
                TableObjectOperation.CREATE,
                new_declaration=ColumnDefinition(
                    ddl_dialect, "code", IntegerType(ddl_dialect)
                ),
                needs_backfill=True,
            ),
        ),
        requested=(AlterTableProperty.COLUMNS,),
    )
    answer = ddl_dialect.suggest_alter_table(request)
    assert answer.state is SuggestionValueState.VALUED
    assert answer.requires_data
    assert answer.data is None
    assert not answer.is_complete
