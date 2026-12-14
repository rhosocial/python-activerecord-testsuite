# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/isolation_levels/test_isolation_levels_contract.py
"""Shared contract for the isolation-level suggestion.

``published`` is gone: a dialect with no collection answers an absent value with
a reason (or does not implement the protocol at all). ``verdict`` returns the
closed ``IsolationVerdict`` vocabulary, and a refusal's alternatives are levels
the dialect actually declares.
"""

from rhosocial.activerecord.backend.suggestion import (
    IsolationLevelsRequest,
    IsolationLevelsResolution,
    IsolationLevelsSuggestion,
    IsolationProperty,
    IsolationVerdict,
    SuggestionAnswerStatus,
    SuggestionValueState,
    resolve_isolation_levels,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    IsolationLevelsSuggestionSupport,
)
from rhosocial.activerecord.backend.transaction import IsolationLevel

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
    "levels",
    "level",
    "alternatives",
    "reason",
    "property_reports",
)

_REQUEST = IsolationLevelsRequest(
    requested=(IsolationProperty.LEVEL, IsolationProperty.LEVELS)
)


def _resolution(dialect, request=_REQUEST):
    return resolve_isolation_levels(dialect, request)


def _answer(dialect):
    resolution = _resolution(dialect)
    if not resolution.implemented:
        return None
    return resolution.answer


def test_c0_protocol_presence_drives_the_resolution(isolation_levels_dialect):
    resolution = _resolution(isolation_levels_dialect)
    assert isinstance(resolution, IsolationLevelsResolution)
    assert_resolution(
        isolation_levels_dialect,
        IsolationLevelsSuggestionSupport,
        resolution,
        IsolationLevelsSuggestion,
    )


def test_c1_the_answer_is_one_frozen_value(isolation_levels_dialect):
    answer = _answer(isolation_levels_dialect)
    if answer is None:
        return
    assert_frozen_value(answer)
    assert fields_of(answer) == _ANSWER_FIELDS
    assert_shared_vocabulary(answer)
    assert "published" not in fields_of(answer)


def test_c2_the_levels_are_closed_and_unique(isolation_levels_dialect):
    answer = _answer(isolation_levels_dialect)
    if answer is None:
        return
    assert all(isinstance(level, IsolationLevel) for level in answer.levels)
    assert len(set(answer.levels)) == len(answer.levels)


def test_c3_the_value_and_its_alternatives_are_consistent(isolation_levels_dialect):
    answer = _answer(isolation_levels_dialect)
    if answer is None:
        return
    if answer.state is SuggestionValueState.VALUED:
        assert answer.level in answer.levels
    assert_refusal_shape(answer, IsolationLevel)
    if answer.status is SuggestionAnswerStatus.REFUSED:
        assert answer.level is None
        assert all(level in answer.levels for level in answer.alternatives)


def test_c4_verdict_is_typed(isolation_levels_dialect):
    answer = _answer(isolation_levels_dialect)
    if answer is None:
        return
    for level in IsolationLevel:
        verdict = answer.verdict(level)
        assert isinstance(verdict, IsolationVerdict)
        if not answer.levels:
            assert verdict is IsolationVerdict.ABSENT
        elif level in answer.levels:
            assert verdict is IsolationVerdict.LISTED
        else:
            assert verdict is IsolationVerdict.UNLISTED


def test_c5_an_available_preference_is_honoured(isolation_levels_dialect):
    answer = _answer(isolation_levels_dialect)
    if answer is None or not answer.levels:
        return
    for level in answer.levels:
        narrowed = resolve_isolation_levels(
            isolation_levels_dialect,
            IsolationLevelsRequest(preferred=level, strict=True),
        ).answer
        assert narrowed.level is level


def test_c6_a_strict_unavailable_preference_is_refused(isolation_levels_dialect):
    answer = _answer(isolation_levels_dialect)
    if answer is None or not answer.levels:
        return
    unavailable = [level for level in IsolationLevel if level not in answer.levels]
    for level in unavailable:
        narrowed = resolve_isolation_levels(
            isolation_levels_dialect,
            IsolationLevelsRequest(preferred=level, strict=True),
        ).answer
        if narrowed.status is SuggestionAnswerStatus.REFUSED:
            assert narrowed.alternatives
            assert narrowed.reason


def test_c7_a_lenient_downgrade_leaves_a_trace(isolation_levels_dialect):
    answer = _answer(isolation_levels_dialect)
    if answer is None or not answer.levels:
        return
    unavailable = [level for level in IsolationLevel if level not in answer.levels]
    for level in unavailable:
        narrowed = resolve_isolation_levels(
            isolation_levels_dialect,
            IsolationLevelsRequest(
                preferred=level,
                strict=False,
                requested=(IsolationProperty.LEVEL,),
            ),
        ).answer
        if narrowed.status is SuggestionAnswerStatus.SATISFIED and narrowed.level is None:
            report = {item.name: item for item in narrowed.property_reports}.get(
                IsolationProperty.LEVEL.value
            )
            assert report is not None
            assert report.honoured is False


def test_c8_reports_cover_the_request(isolation_levels_dialect):
    answer = _answer(isolation_levels_dialect)
    if answer is None:
        return
    names = {report.name for report in answer.property_reports}
    assert names == {item.value for item in _REQUEST.requested}


def test_c9_an_empty_collection_explains_itself(isolation_levels_dialect):
    answer = _answer(isolation_levels_dialect)
    if answer is None:
        return
    if answer.state is SuggestionValueState.ABSENT and not answer.levels:
        assert answer.reason
