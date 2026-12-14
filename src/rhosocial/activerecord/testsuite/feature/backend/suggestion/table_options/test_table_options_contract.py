# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/table_options/test_table_options_contract.py
"""Shared contract for the three CREATE TABLE option suggestions.

Each family either implements its protocol -- and then answers with its frozen
value -- or is a structural skip. A value never carries a private state word:
``no-protocol`` is a resolution, not an answer. A refusal is absent, names
alternatives and gives a reason.
"""

from rhosocial.activerecord.backend.suggestion import (
    CreateTableLayoutProperty,
    CreateTableLayoutRequest,
    CreateTableLayoutResolution,
    CreateTableLayoutStrategy,
    CreateTableLayoutSuggestion,
    StorageEngineProfile,
    StorageEngineProperty,
    StorageEngineRequest,
    StorageEngineResolution,
    StorageEngineSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TextEncodingProfile,
    TextEncodingProperty,
    TextEncodingRequest,
    TextEncodingResolution,
    TextEncodingSuggestion,
    resolve_create_table_layout_suggestion,
    resolve_storage_engine_suggestion,
    resolve_text_encoding_suggestion,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    CreateTableLayoutSuggestionSupport,
    StorageEngineSuggestionSupport,
    TextEncodingSuggestionSupport,
)

from ..contracts import (
    assert_frozen_value,
    assert_refusal_shape,
    assert_reports_cover,
    assert_resolution,
    assert_shared_vocabulary,
    fields_of,
)

_LAYOUT_FIELDS = (
    "status",
    "state",
    "strategy",
    "inline_index",
    "inline_comment",
    "alternatives",
    "reason",
    "property_reports",
)
_ENGINE_FIELDS = (
    "status",
    "state",
    "selected",
    "alternatives",
    "reason",
    "property_reports",
)
_ENCODING_FIELDS = _ENGINE_FIELDS

_LAYOUT_REQUEST = CreateTableLayoutRequest(
    has_indexes=True,
    has_comments=True,
    requested=(
        CreateTableLayoutProperty.INLINE_INDEX,
        CreateTableLayoutProperty.INLINE_COMMENT,
    ),
)


def _layout(dialect):
    return resolve_create_table_layout_suggestion(dialect, _LAYOUT_REQUEST)


def _engine(dialect):
    return resolve_storage_engine_suggestion(
        dialect,
        StorageEngineRequest(
            needs_transactions=True,
            needs_foreign_keys=True,
            requested=(StorageEngineProperty.TRANSACTIONAL,),
        ),
    )


def _encoding(dialect):
    return resolve_text_encoding_suggestion(
        dialect,
        TextEncodingRequest(
            requires_supplementary_planes=True,
            requested=(TextEncodingProperty.SUPPLEMENTARY_PLANES,),
        ),
    )


def test_c0_layout_protocol_presence_drives_resolution(table_options_dialect):
    resolution = _layout(table_options_dialect)
    assert_resolution(
        table_options_dialect,
        CreateTableLayoutSuggestionSupport,
        resolution,
        CreateTableLayoutSuggestion,
    )


def test_c1_layout_is_one_frozen_value(table_options_dialect):
    resolution = _layout(table_options_dialect)
    if not resolution.implemented:
        return
    answer = resolution.answer
    assert_frozen_value(answer)
    assert fields_of(answer) == _LAYOUT_FIELDS
    assert_shared_vocabulary(answer)


def test_c2_layout_strategy_and_flags_agree(table_options_dialect):
    resolution = _layout(table_options_dialect)
    if not resolution.implemented:
        return
    answer = resolution.answer
    if answer.strategy is not None:
        assert isinstance(answer.strategy, CreateTableLayoutStrategy)
    if answer.strategy is CreateTableLayoutStrategy.SINGLE:
        assert answer.inline_index and answer.inline_comment
    if answer.strategy is CreateTableLayoutStrategy.SPLIT:
        assert not (answer.inline_index and answer.inline_comment)
    if answer.state is SuggestionValueState.ABSENT:
        assert not answer.inline_index and not answer.inline_comment


def test_c3_layout_refusal_is_explicit(table_options_dialect):
    resolution = _layout(table_options_dialect)
    if not resolution.implemented:
        return
    assert_refusal_shape(resolution.answer, CreateTableLayoutStrategy)


def test_c4_layout_reports_cover_the_request(table_options_dialect):
    resolution = _layout(table_options_dialect)
    if not resolution.implemented:
        return
    assert_reports_cover(resolution.answer, _LAYOUT_REQUEST.requested)


def test_c5_storage_engine_contract(table_options_dialect):
    dialect = table_options_dialect
    resolution = _engine(dialect)
    assert isinstance(resolution, StorageEngineResolution)
    assert_resolution(
        dialect, StorageEngineSuggestionSupport, resolution, StorageEngineSuggestion
    )
    if not resolution.implemented:
        return
    answer = resolution.answer
    assert_frozen_value(answer)
    assert fields_of(answer) == _ENGINE_FIELDS
    assert_shared_vocabulary(answer)
    assert_refusal_shape(answer, StorageEngineProfile)
    if answer.selected is not None:
        assert isinstance(answer.selected, StorageEngineProfile)
        assert answer.selected.satisfies(
            StorageEngineRequest(needs_transactions=True, needs_foreign_keys=True)
        )


def test_c6_text_encoding_contract(table_options_dialect):
    dialect = table_options_dialect
    resolution = _encoding(dialect)
    assert isinstance(resolution, TextEncodingResolution)
    assert_resolution(
        dialect, TextEncodingSuggestionSupport, resolution, TextEncodingSuggestion
    )
    if not resolution.implemented:
        return
    answer = resolution.answer
    assert_frozen_value(answer)
    assert fields_of(answer) == _ENCODING_FIELDS
    assert_shared_vocabulary(answer)
    assert_refusal_shape(answer, TextEncodingProfile)
    if answer.selected is not None:
        assert isinstance(answer.selected, TextEncodingProfile)
        assert answer.selected.supplementary_planes


def test_c7_no_private_state_word():
    """The retired words are not accepted by any of the three values."""
    for value_class in (CreateTableLayoutSuggestion, StorageEngineSuggestion, TextEncodingSuggestion):
        assert "published" not in {field.name for field in value_class.__dataclass_fields__.values()}
    assert not hasattr(CreateTableLayoutSuggestion, "published")
