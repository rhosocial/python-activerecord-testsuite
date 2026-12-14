# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/batch_limits/test_batch_limits_contract.py
"""Shared contract for the batch-limit suggestion.

A dimension is ``None`` (no static limit) or a legal number; an answer with no
dimension is ``satisfied/absent``, not a refusal. A refusal names a strategy
and a reason, and a planned statement that exceeds a declared dimension is
refused here rather than raising later at execution.
"""

from types import SimpleNamespace

from rhosocial.activerecord.backend.suggestion import (
    BatchLimitProperty,
    BatchLimitsRequest,
    BatchLimitsResolution,
    BatchLimitsSuggestion,
    BatchLimitStrategy,
    BatchOperationKind,
    SuggestionAnswerStatus,
    SuggestionValueState,
    resolve_batch_limits,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    BatchLimitsSuggestionSupport,
)
from rhosocial.activerecord.base.bulk_operations import _BatchSizingMixin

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
    "max_rows",
    "max_parameters",
    "max_sql_length",
    "default_rows",
    "rows_per_statement",
    "alternatives",
    "reason",
    "property_reports",
)

_REQUEST = BatchLimitsRequest(
    operation=BatchOperationKind.INSERT,
    parameters_per_row=3,
    row_count=4,
    requested=(
        BatchLimitProperty.MAX_ROWS,
        BatchLimitProperty.MAX_PARAMETERS,
        BatchLimitProperty.MAX_SQL_LENGTH,
        BatchLimitProperty.ROWS_PER_STATEMENT,
    ),
)


def _resolution(dialect):
    return resolve_batch_limits(dialect, _REQUEST)


def _answer(dialect):
    resolution = _resolution(dialect)
    if not resolution.implemented:
        return None
    return resolution.answer


def test_c0_protocol_presence_drives_the_resolution(batch_limits_dialect):
    resolution = _resolution(batch_limits_dialect)
    assert isinstance(resolution, BatchLimitsResolution)
    assert_resolution(
        batch_limits_dialect,
        BatchLimitsSuggestionSupport,
        resolution,
        BatchLimitsSuggestion,
    )


def test_c1_the_answer_is_one_frozen_value(batch_limits_dialect):
    answer = _answer(batch_limits_dialect)
    if answer is None:
        return
    assert_frozen_value(answer)
    assert fields_of(answer) == _ANSWER_FIELDS
    assert_shared_vocabulary(answer)


def test_c2_every_dimension_is_in_its_legal_domain(batch_limits_dialect):
    answer = _answer(batch_limits_dialect)
    if answer is None:
        return
    for value in (answer.max_rows, answer.max_parameters, answer.default_rows):
        assert value is None or value >= 0
    assert answer.max_sql_length is None or answer.max_sql_length > 0
    assert answer.rows_per_statement is None or answer.rows_per_statement >= 0


def test_c3_a_refusal_is_explicit(batch_limits_dialect):
    answer = _answer(batch_limits_dialect)
    if answer is None:
        return
    assert_refusal_shape(answer, BatchLimitStrategy)
    if answer.status is SuggestionAnswerStatus.REFUSED:
        assert all(
            value is None
            for value in (
                answer.max_rows,
                answer.max_parameters,
                answer.max_sql_length,
                answer.default_rows,
                answer.rows_per_statement,
            )
        )


def test_c4_rows_per_statement_agrees_with_the_dimensions(batch_limits_dialect):
    answer = _answer(batch_limits_dialect)
    if answer is None or answer.status is SuggestionAnswerStatus.REFUSED:
        return
    if answer.rows_per_statement is None:
        return
    limit = answer.rows_per_batch(_REQUEST.parameters_per_row)
    if limit is not None:
        assert answer.rows_per_statement <= limit
    assert answer.rows_per_statement <= _REQUEST.row_count


def test_c5_a_refusal_has_a_real_strategy(batch_limits_dialect):
    answer = _answer(batch_limits_dialect)
    if answer is None or answer.status is not SuggestionAnswerStatus.REFUSED:
        return
    assert BatchLimitStrategy.SMALLER_BATCH in answer.alternatives


def test_c6_an_oversized_statement_is_refused_not_raised(batch_limits_dialect):
    """The suggestion answers; it never raises for a request it can judge."""
    request = BatchLimitsRequest(
        operation=BatchOperationKind.INSERT,
        parameters_per_row=10_000,
        row_count=10_000,
    )
    resolution = resolve_batch_limits(batch_limits_dialect, request)
    if not resolution.implemented:
        return
    answer = resolution.answer
    if answer.max_parameters is not None:
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert answer.alternatives


def test_c7_reports_cover_the_request(batch_limits_dialect):
    answer = _answer(batch_limits_dialect)
    if answer is None:
        return
    names = {report.name for report in answer.property_reports}
    assert names == {item.value for item in _REQUEST.requested}


def test_c8_the_arithmetic_is_pure(batch_limits_dialect):
    answer = _answer(batch_limits_dialect)
    if answer is None:
        return
    assert answer.rows_per_batch(0) == answer.rows_per_batch(0)
    assert answer.default_batch_size(100) == answer.default_batch_size(100)
    if answer.state is SuggestionValueState.ABSENT:
        assert answer.max_rows is None


_DEFAULT_BATCH_REQUEST = BatchLimitsRequest()


class _RecordingBatchDialect:
    """A dialect that records the request the AR batch path builds."""

    def __init__(self):
        self.requests = []

    def suggest_batch_limits(
        self, request: BatchLimitsRequest = _DEFAULT_BATCH_REQUEST
    ) -> BatchLimitsSuggestion:
        self.requests.append(request)
        return BatchLimitsSuggestion(max_rows=10)


def test_c9_the_ar_batch_path_states_the_operation():
    dialect = _RecordingBatchDialect()

    class _Model(_BatchSizingMixin):
        @classmethod
        def backend(cls):
            return SimpleNamespace(dialect=dialect)

    assert _Model._effective_batch_size(None, 3, BatchOperationKind.UPDATE) == 10
    request = dialect.requests[-1]
    assert request.operation is BatchOperationKind.UPDATE
    assert request.parameters_per_row == 3
