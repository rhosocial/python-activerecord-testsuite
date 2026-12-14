# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/contracts.py
"""Assertions every suggestion contract repeats, written once.

A suggestion family answers one facts-only request through one protocol with
one frozen value; a backend that has no decision point is a structural skip
(``implemented=False``, no answer), never an ``absent`` value.
"""

from enum import Enum

import dataclasses

import pytest

from rhosocial.activerecord.backend.suggestion import (
    SuggestionAnswerStatus,
    SuggestionValueState,
)


def fields_of(value) -> tuple:
    """The serialized field names of a dataclass value, in declaration order."""
    return tuple(field.name for field in dataclasses.fields(value))


def assert_frozen_value(value) -> None:
    """The answer is a frozen dataclass instance, not a class or a dict."""
    assert dataclasses.is_dataclass(value) and not isinstance(value, type)
    assert value.__dataclass_params__.frozen
    first = dataclasses.fields(value)[0].name
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(value, first, "mutated")


def assert_shared_vocabulary(answer) -> None:
    """Status and state are the shared enums, never private strings."""
    assert isinstance(answer.status, SuggestionAnswerStatus)
    assert isinstance(answer.state, SuggestionValueState)


def assert_resolution(dialect, protocol, resolution, answer_type) -> None:
    """Protocol presence drives the resolution; absence is a structural skip."""
    implemented = isinstance(dialect, protocol)
    assert resolution.implemented is implemented
    if implemented:
        assert isinstance(resolution.answer, answer_type)
    else:
        assert resolution.answer is None


def assert_refusal_shape(answer, allowed_alternative_types=()) -> None:
    """A refusal is absent, names alternatives and explains itself."""
    if answer.status is not SuggestionAnswerStatus.REFUSED:
        return
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives, "a refusal without alternatives is a dead end"
    assert answer.reason, "a refusal explains why; the status alone is not a reason"
    if allowed_alternative_types:
        for alternative in answer.alternatives:
            assert isinstance(alternative, allowed_alternative_types), (
                f"{alternative!r} is not a typed alternative"
            )


def assert_reports_cover(answer, requested) -> None:
    """Every requested property is reported, and nothing unrequested is."""
    names = {report.name for report in answer.property_reports}
    wanted = {
        item.value if isinstance(item, Enum) else str(item) for item in requested
    }
    assert names == wanted
