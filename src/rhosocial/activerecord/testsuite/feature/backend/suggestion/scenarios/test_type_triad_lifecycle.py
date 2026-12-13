# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/scenarios/test_type_triad_lifecycle.py
"""The type triad, end to end: column class, DDL declaration, value adapter."""

from datetime import date, datetime
from decimal import Decimal

import pytest
from rhosocial.activerecord.backend.suggestion.protocols import (
    ColumnTypeSuggestionSupport,
    DataAdapterSuggestionSupport,
    DataTypeSuggestionSupport,
)

pytestmark = [
    # Suggestion points answer with plans, not booleans, so the marker can only
    # assert that the protocol is present; the tests check the answers.
    pytest.mark.requires_protocol((ColumnTypeSuggestionSupport, None)),
    pytest.mark.requires_protocol((DataTypeSuggestionSupport, None)),
    pytest.mark.requires_protocol((DataAdapterSuggestionSupport, None)),
]


def test_bare_field_round_trip(bare_model_class, suggestion_schema):
    """A bare field of each kind is written through the suggested adapter and
    reads back equal, so the three suggestion tables describe one value.

    The byte payload is UTF-8-decodable on purpose: some drivers return
    non-UTF-8 ``String`` content as hexadecimal text on read-back and cannot
    be told apart from a payload that really is that text. That limitation
    belongs to the driver, not to the suggestion, and is recorded in the
    affected backend's adapter docs.
    """
    row = bare_model_class(
        id=101,
        text="hello",
        whole=7,
        real=1.25,
        amount=Decimal("12.34"),
        flag=True,
        payload=b"binary-ok",
        day=date(2024, 1, 2),
        moment=datetime(2024, 1, 2, 3, 4, 5, 123000),
    )
    row.save()

    found = bare_model_class.find_one(101)
    assert found is not None, "the row written through the suggested adapter was not found"

    assert found.text == "hello"
    assert found.whole == 7
    assert found.real == pytest.approx(1.25)
    assert found.amount == Decimal("12.34")
    assert bool(found.flag) is True
    assert bytes(found.payload) == b"binary-ok"
    assert found.day == date(2024, 1, 2)
    assert found.moment.replace(tzinfo=None) == datetime(2024, 1, 2, 3, 4, 5, 123000)
