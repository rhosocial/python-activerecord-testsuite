# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/create_table/test_create_table_layout_contract.py
"""The create-table layout suggestion: every backend that implements the
protocol must answer a frozen, self-consistent value.

Backends that do not implement the protocol are structurally skipped (no false
requirement), mirroring the other suggestion contracts.
"""

import dataclasses

import pytest

from rhosocial.activerecord.backend.suggestion import (
    CreateTableLayoutProperty,
    CreateTableLayoutRequest,
    CreateTableLayoutStrategy,
    CreateTableLayoutSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    resolve_create_table_layout_suggestion,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    CreateTableLayoutSuggestionSupport,
)

_REQUEST = CreateTableLayoutRequest(
    has_indexes=True,
    has_comments=True,
    requested=(
        CreateTableLayoutProperty.INLINE_INDEX,
        CreateTableLayoutProperty.INLINE_COMMENT,
    ),
)


def _answer(ddl_dialect):
    resolution = resolve_create_table_layout_suggestion(ddl_dialect, _REQUEST)
    if not resolution.implemented:
        pytest.skip("dialect has no create-table layout suggestion protocol")
    return resolution.answer


def test_layout_suggestion_is_frozen_value(ddl_dialect):
    layout = _answer(ddl_dialect)
    assert dataclasses.is_dataclass(layout)
    assert layout.__dataclass_params__.frozen
    assert isinstance(layout, CreateTableLayoutSuggestion)
    assert isinstance(layout.status, SuggestionAnswerStatus)
    assert isinstance(layout.state, SuggestionValueState)
    assert layout.strategy is None or isinstance(
        layout.strategy, CreateTableLayoutStrategy
    )


def test_layout_flags_consistent_with_strategy(ddl_dialect):
    layout = _answer(ddl_dialect)
    if layout.strategy is CreateTableLayoutStrategy.SINGLE:
        assert layout.inline_index is True
        assert layout.inline_comment is True
    elif layout.strategy is CreateTableLayoutStrategy.SPLIT:
        assert not (layout.inline_index and layout.inline_comment)
    else:
        assert layout.inline_index is False
        assert layout.inline_comment is False


def test_layout_matches_capability_switches(ddl_dialect):
    """The suggestion must agree with the dialect's rendering capability gates."""
    if not isinstance(ddl_dialect, CreateTableLayoutSuggestionSupport):
        pytest.skip("dialect has no create-table layout suggestion protocol")
    layout = _answer(ddl_dialect)
    assert layout.inline_index == ddl_dialect.supports_inline_index()
    assert layout.inline_comment == ddl_dialect.supports_table_comment()
