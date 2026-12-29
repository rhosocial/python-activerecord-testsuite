# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/upsert/test_upsert_contract.py
"""The upsert suggestion: one request shape, every dialect.

The contract does not prescribe a mechanism per engine. It asserts the
implications every dialect must respect:

* a view is not assumed writable, and a refusal names that route;
* a satisfied answer is backed by the dialect's own ``on_conflict`` clause switch;
* a dialect that cannot name a conflict target refuses a request that names one
  (it may never answer ``IMPLICIT`` for a named target);
* the same holds for DO NOTHING, for a WHERE on the update branch, for the
  index predicate of a partial unique index, and for a named constraint;
* a satisfied answer never downgrades: a named target comes back ``EXPLICIT``;
* a refusal carries no mechanism and a non-empty reason;
* answering a request never raises -- a refusal is a value.

The request asks only what ActiveRecord can supply uniformly; the version lives
on the dialect. A dialect without the decision point is skipped by the
``requires_protocol`` marker, never treated as a successful answer.
"""

from __future__ import annotations

import pytest

from rhosocial.activerecord.backend.suggestion import (
    ConflictAction,
    ObjectKind,
    SuggestionAnswerStatus,
    UpsertFallback,
    UpsertMechanism,
    UpsertRequest,
    UpsertSuggestion,
    UpsertTargetMode,
    resolve_upsert,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    UpsertSuggestionSupport,
)
from rhosocial.activerecord.testsuite.utils import requires_protocol

pytestmark = [pytest.mark.feature, requires_protocol(UpsertSuggestionSupport)]


def _answer(dialect, request: UpsertRequest) -> UpsertSuggestion:
    """Ask the dialect and return its shared answer value."""
    resolution = resolve_upsert(dialect, request)
    assert resolution.implemented is True
    answer = resolution.answer
    assert isinstance(answer, UpsertSuggestion)
    return answer


def _target_request() -> UpsertRequest:
    """An intent that names a uniqueness and updates two columns."""
    return UpsertRequest(
        action=ConflictAction.DO_UPDATE,
        target=("owner_key", "idempotency_key"),
        update_columns=("expires_at", "updated_at"),
    )


def test_a_table_request_is_answered_with_the_shared_value(dialect):
    answer = _answer(dialect, UpsertRequest(action=ConflictAction.DO_NOTHING))

    if answer.status is SuggestionAnswerStatus.REFUSED:
        assert answer.mechanism is None
        assert answer.target_mode is None
        assert answer.reason
    else:
        assert answer.mechanism in (
            UpsertMechanism.CONFLICT_CLAUSE,
            UpsertMechanism.DUPLICATE_KEY_CLAUSE,
        )
        assert answer.target_mode in (
            UpsertTargetMode.EXPLICIT,
            UpsertTargetMode.IMPLICIT,
        )


def test_a_satisfied_answer_is_backed_by_the_clause_form(dialect):
    answer = _answer(dialect, _target_request())
    if answer.status is SuggestionAnswerStatus.REFUSED:
        return

    assert dialect.supports_on_conflict_clause() is True


def test_a_named_target_is_refused_when_it_cannot_be_named(dialect):
    if dialect.supports_on_conflict_target():
        pytest.skip("this dialect can name a conflict target")

    answer = _answer(dialect, _target_request())
    assert answer.status is SuggestionAnswerStatus.REFUSED


def test_do_nothing_is_refused_when_the_clause_cannot_express_it(dialect):
    if dialect.supports_on_conflict_do_nothing():
        pytest.skip("this dialect can express DO NOTHING")

    answer = _answer(dialect, UpsertRequest(action=ConflictAction.DO_NOTHING))
    assert answer.status is SuggestionAnswerStatus.REFUSED


def test_a_guard_is_refused_when_the_update_branch_has_no_where(dialect):
    if dialect.supports_on_conflict_update_where():
        pytest.skip("this dialect can guard the update branch")

    answer = _answer(
        dialect,
        UpsertRequest(
            action=ConflictAction.DO_UPDATE,
            target=("owner_key",),
            update_columns=("expires_at",),
            guarded_update=True,
        ),
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED


def test_a_target_predicate_is_refused_when_no_partial_index_is_inferred(dialect):
    if dialect.supports_on_conflict_target_where():
        pytest.skip("this dialect can infer a partial unique index")

    answer = _answer(
        dialect,
        UpsertRequest(
            action=ConflictAction.DO_NOTHING,
            target=("owner_key",),
            target_guarded=True,
        ),
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED


def test_a_named_constraint_is_refused_when_it_cannot_be_named(dialect):
    if dialect.supports_on_conflict_constraint():
        pytest.skip("this dialect can name a constraint target")

    answer = _answer(
        dialect,
        UpsertRequest(
            action=ConflictAction.DO_UPDATE,
            constraint="ux_owner_key",
            update_columns=("expires_at",),
        ),
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED


def test_a_view_is_refused_with_the_writable_object_route(dialect):
    answer = _answer(
        dialect,
        UpsertRequest(
            action=ConflictAction.DO_NOTHING, object_kind=ObjectKind.VIEW
        ),
    )

    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert UpsertFallback.WRITABLE_OBJECT in answer.alternatives
    assert answer.reason


def test_a_satisfied_answer_never_downgrades_a_named_target(dialect):
    answer = _answer(dialect, _target_request())
    if answer.status is SuggestionAnswerStatus.REFUSED:
        return

    assert answer.target_mode is UpsertTargetMode.EXPLICIT


def test_a_constraint_target_is_explicit_when_supported(dialect):
    if not dialect.supports_on_conflict_constraint():
        pytest.skip("this dialect cannot name a constraint target")

    answer = _answer(
        dialect,
        UpsertRequest(
            action=ConflictAction.DO_UPDATE,
            constraint="ux_owner_key",
            update_columns=("expires_at",),
        ),
    )
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.target_mode is UpsertTargetMode.EXPLICIT


def test_answering_never_raises(dialect):
    requests = (
        UpsertRequest(action=ConflictAction.DO_NOTHING),
        _target_request(),
        UpsertRequest(
            action=ConflictAction.DO_UPDATE,
            update_columns=("expires_at",),
        ),
        UpsertRequest(
            action=ConflictAction.DO_UPDATE,
            target=("owner_key",),
            update_columns=("expires_at",),
            guarded_update=True,
        ),
        UpsertRequest(
            action=ConflictAction.DO_NOTHING,
            target=("owner_key",),
            target_guarded=True,
        ),
        UpsertRequest(
            action=ConflictAction.DO_UPDATE,
            constraint="ux_owner_key",
            update_columns=("expires_at",),
            bulk=True,
        ),
        UpsertRequest(
            action=ConflictAction.DO_NOTHING, object_kind=ObjectKind.VIEW
        ),
    )
    for request in requests:
        resolution = resolve_upsert(dialect, request)
        assert resolution.implemented is True
        assert isinstance(resolution.answer, UpsertSuggestion)
