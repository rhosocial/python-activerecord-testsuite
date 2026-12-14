# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/create_table/test_create_table_layout_contract.py
"""The create-table layout suggestion: protocol presence, answer shape, refusal
shape and structural skip.

A backend that implements the protocol must answer a frozen, self-consistent
value; one that does not is a structural skip (``implemented=False``), never an
``absent`` answer.
"""

import pytest
from rhosocial.activerecord.backend.suggestion import (
    CreateTableLayoutProperty,
    CreateTableLayoutRequest,
    CreateTableLayoutStrategy,
    CreateTableLayoutSuggestion,
    resolve_create_table_layout_suggestion,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    CreateTableLayoutSuggestionSupport,
)

from ..contracts import (
    assert_frozen_value,
    assert_refusal_shape,
    assert_reports_cover,
    assert_resolution,
    assert_shared_vocabulary,
    fields_of,
)

#: The exact serialized fields of the layout value.
LAYOUT_FIELDS = (
    "status",
    "state",
    "strategy",
    "inline_index",
    "inline_comment",
    "alternatives",
    "reason",
    "property_reports",
)

_REQUEST = CreateTableLayoutRequest(
    has_indexes=True,
    has_comments=True,
    requested=(
        CreateTableLayoutProperty.INLINE_INDEX,
        CreateTableLayoutProperty.INLINE_COMMENT,
    ),
)


def _resolution(ddl_dialect):
    return resolve_create_table_layout_suggestion(ddl_dialect, _REQUEST)


def _answer(ddl_dialect):
    resolution = _resolution(ddl_dialect)
    if not resolution.implemented:
        pytest.skip("dialect has no create-table layout suggestion protocol")
    return resolution.answer


def test_layout_resolution_is_structural(ddl_dialect):
    assert_resolution(
        ddl_dialect,
        CreateTableLayoutSuggestionSupport,
        _resolution(ddl_dialect),
        CreateTableLayoutSuggestion,
    )


def test_layout_suggestion_is_frozen_value(ddl_dialect):
    layout = _answer(ddl_dialect)
    assert isinstance(layout, CreateTableLayoutSuggestion)
    assert_frozen_value(layout)
    assert fields_of(layout) == LAYOUT_FIELDS
    assert_shared_vocabulary(layout)
    assert layout.strategy is None or isinstance(layout.strategy, CreateTableLayoutStrategy)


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


def test_layout_refusal_is_explicit(ddl_dialect):
    answer = _answer(ddl_dialect)
    assert_refusal_shape(answer, CreateTableLayoutStrategy)


def test_layout_reports_cover_the_request(ddl_dialect):
    answer = _answer(ddl_dialect)
    assert_reports_cover(answer, _REQUEST.requested)
