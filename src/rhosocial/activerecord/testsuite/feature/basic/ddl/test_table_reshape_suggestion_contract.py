# src/rhosocial/activerecord/testsuite/feature/basic/ddl/test_table_reshape_suggestion_contract.py
"""The table-reshape suggestion contract, exercised on every adapted dialect.

A backend either implements the reshape/swap/copy protocols or is structurally
skipped.  An answer is either a complete, executable payload or an explicit
refusal: a satisfied answer must carry the statements for every step and every
sub-plan it reports, and a refusal must be empty, explained and point at an
alternative.  Split and merge answers must carry one swap and one copy per
target table they claim.
"""

import pytest

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    ColumnConstraint,
    ColumnDefinition,
    ColumnPrimaryKeyConstraint,
    CreateTableStatement,
)
from rhosocial.activerecord.backend.expression.types import IntegerType, TextType
from rhosocial.activerecord.backend.suggestion import (
    DataCopyRequest,
    DataCopyRoute,
    DataCopySuggestion,
    ReshapeMode,
    ReshapeProperty,
    ReshapeRoute,
    SuggestionAnswerStatus,
    SuggestionValueState,
    SwapStrategy,
    TableReshapeRequest,
    TableReshapeSuggestion,
    TableSwapRequest,
    TableSwapSuggestion,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    DataCopySuggestionSupport,
    TableReshapeSuggestionSupport,
    TableSwapSuggestionSupport,
)


def _table(ddl_dialect, name):
    return Table(ddl_dialect, name)


def _declaration(ddl_dialect, table, *columns):
    definitions = []
    for name in columns:
        definitions.append(
            ColumnDefinition(
                ddl_dialect,
                name,
                IntegerType(ddl_dialect) if name == "id" else TextType(ddl_dialect),
                constraints=(
                    [
                        ColumnConstraint(
                            ddl_dialect,
                            branch=ColumnPrimaryKeyConstraint(ddl_dialect),
                        )
                    ]
                    if name == "id"
                    else None
                ),
            )
        )
    return CreateTableStatement(ddl_dialect, table, definitions)


def _assert_refusal(answer):
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.reason
    assert answer.alternatives
    assert not answer.is_actionable


def _assert_swap_is_complete(answer: TableSwapSuggestion):
    if answer.status is SuggestionAnswerStatus.REFUSED:
        _assert_refusal(answer)
        return False
    assert answer.state is SuggestionValueState.VALUED
    assert answer.is_actionable
    assert answer.statements
    assert answer.steps
    for step in answer.steps:
        assert step.statement is not None
    if answer.strategy is SwapStrategy.SEQUENTIAL_WINDOW:
        assert answer.window
    if answer.strategy in (
        SwapStrategy.ATOMIC_MULTI_RENAME,
        SwapStrategy.TRANSACTIONAL_RENAMES,
        SwapStrategy.SWAP_WITH,
    ):
        assert answer.atomic
    return True


def _assert_copy_is_complete(answer: DataCopySuggestion):
    if answer.status is SuggestionAnswerStatus.REFUSED:
        _assert_refusal(answer)
        return False
    assert answer.state is SuggestionValueState.VALUED
    assert answer.is_actionable
    if answer.route is DataCopyRoute.INSERT_SELECT:
        assert answer.chunk_key
    else:
        assert answer.copy_statements
    return True


def _assert_reshape_is_complete(answer: TableReshapeSuggestion):
    if answer.status is SuggestionAnswerStatus.REFUSED:
        _assert_refusal(answer)
        return False
    assert answer.state is SuggestionValueState.VALUED
    assert answer.is_actionable
    for step in answer.steps:
        assert step.statement is not None
    if answer.route is ReshapeRoute.NATIVE:
        assert answer.native is not None
        assert answer.native.is_actionable
    else:
        assert answer.swaps
        assert all(swap.is_actionable for swap in answer.swaps)
        assert answer.copies
        assert all(copy.is_actionable for copy in answer.copies)
    return True


def test_reshape_suggestion_is_complete_or_refused(ddl_dialect):
    if not isinstance(ddl_dialect, TableReshapeSuggestionSupport):
        pytest.skip("dialect has no table-reshape suggestion protocol")

    source = _table(ddl_dialect, "ar_reshape_contract")
    target = _table(ddl_dialect, "ar_reshape_contract")
    staging = _table(ddl_dialect, "ar_reshape_contract__staging")
    request = TableReshapeRequest(
        mode=ReshapeMode.RESHAPE,
        sources=(source,),
        targets=(target,),
        target_declarations=(_declaration(ddl_dialect, staging, "id", "code"),),
        staging_names=("ar_reshape_contract__staging",),
        backup_names=("ar_reshape_contract__backup",),
        column_mappings=((("id", "id"), ("code", "code")),),
        requested=(ReshapeProperty.ROUTE,),
    )
    answer = ddl_dialect.suggest_table_reshape(request)

    assert _assert_reshape_is_complete(answer)
    assert answer.mode is ReshapeMode.RESHAPE
    if answer.status is SuggestionAnswerStatus.SATISFIED:
        assert answer.reports_cover((ReshapeProperty.ROUTE,))


def test_swap_suggestion_replaces_an_existing_table(ddl_dialect):
    if not isinstance(ddl_dialect, TableSwapSuggestionSupport):
        pytest.skip("dialect has no table-swap suggestion protocol")

    request = TableSwapRequest(
        staging_name="ar_reshape_contract__staging",
        table=_table(ddl_dialect, "ar_reshape_contract"),
        backup_name="ar_reshape_contract__backup",
    )
    answer = ddl_dialect.suggest_table_swap(request)
    _assert_swap_is_complete(answer)


def test_swap_suggestion_names_a_new_target_table(ddl_dialect):
    if not isinstance(ddl_dialect, TableSwapSuggestionSupport):
        pytest.skip("dialect has no table-swap suggestion protocol")

    request = TableSwapRequest(
        staging_name="ar_reshape_branch__staging",
        final_name="ar_reshape_branch",
    )
    answer = ddl_dialect.suggest_table_swap(request)
    _assert_swap_is_complete(answer)


def test_copy_suggestion_batches_or_names_its_statements(ddl_dialect):
    if not isinstance(ddl_dialect, DataCopySuggestionSupport):
        pytest.skip("dialect has no data-copy suggestion protocol")

    request = DataCopyRequest(
        source=_table(ddl_dialect, "ar_reshape_contract"),
        target=_table(ddl_dialect, "ar_reshape_contract__staging"),
        columns=(("id", "id"), ("code", "code")),
        chunk_key=("id",),
        batch_size=100,
    )
    answer = ddl_dialect.suggest_data_copy(request)
    _assert_copy_is_complete(answer)


def test_split_suggestion_answers_per_target_or_refuses(ddl_dialect):
    if not isinstance(ddl_dialect, TableReshapeSuggestionSupport):
        pytest.skip("dialect has no table-reshape suggestion protocol")

    source = _table(ddl_dialect, "ar_reshape_contract")
    left = _table(ddl_dialect, "ar_reshape_contract_a")
    right = _table(ddl_dialect, "ar_reshape_contract_b")
    left_staging = _table(ddl_dialect, "ar_reshape_contract_a__staging")
    right_staging = _table(ddl_dialect, "ar_reshape_contract_b__staging")
    request = TableReshapeRequest(
        mode=ReshapeMode.SPLIT,
        sources=(source,),
        targets=(left, right),
        target_declarations=(
            _declaration(ddl_dialect, left_staging, "id", "code"),
            _declaration(ddl_dialect, right_staging, "id", "code"),
        ),
        staging_names=(
            "ar_reshape_contract_a__staging",
            "ar_reshape_contract_b__staging",
        ),
        backup_names=("ar_reshape_contract__backup",),
    )
    answer = ddl_dialect.suggest_table_reshape(request)

    if not _assert_reshape_is_complete(answer):
        return
    assert answer.mode is ReshapeMode.SPLIT
    assert len(answer.swaps) == len(request.targets)
    assert len(answer.copies) == len(request.targets)


def test_merge_suggestion_answers_per_source_or_refuses(ddl_dialect):
    if not isinstance(ddl_dialect, TableReshapeSuggestionSupport):
        pytest.skip("dialect has no table-reshape suggestion protocol")

    left = _table(ddl_dialect, "ar_reshape_contract_a")
    right = _table(ddl_dialect, "ar_reshape_contract_b")
    target = _table(ddl_dialect, "ar_reshape_contract")
    staging = _table(ddl_dialect, "ar_reshape_contract__staging")
    request = TableReshapeRequest(
        mode=ReshapeMode.MERGE,
        sources=(left, right),
        targets=(target,),
        target_declarations=(_declaration(ddl_dialect, staging, "id", "code"),),
        staging_names=("ar_reshape_contract__staging",),
        backup_names=(
            "ar_reshape_contract_a__backup",
            "ar_reshape_contract_b__backup",
        ),
    )
    answer = ddl_dialect.suggest_table_reshape(request)

    if not _assert_reshape_is_complete(answer):
        return
    assert answer.mode is ReshapeMode.MERGE
    assert len(answer.copies) == len(request.sources)
