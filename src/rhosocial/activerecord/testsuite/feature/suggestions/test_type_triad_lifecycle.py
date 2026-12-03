# src/rhosocial/activerecord/testsuite/feature/suggestions/test_type_triad_lifecycle.py
"""The type triad, end to end: column class, DDL declaration, value adapter."""

from datetime import date, datetime
from decimal import Decimal

import pytest


def test_bare_field_round_trip(bare_model_class, suggestion_schema):
    """A bare field of each kind is written through the suggested adapter and
    reads back equal, so the three suggestion tables describe one value."""
    row = bare_model_class(
        id=101,
        text="hello",
        whole=7,
        real=1.25,
        amount=Decimal("12.34"),
        flag=True,
        payload=b"\x00\xff",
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
    assert bytes(found.payload) == b"\x00\xff"
    assert found.day == date(2024, 1, 2)
    assert found.moment.replace(tzinfo=None) == datetime(2024, 1, 2, 3, 4, 5, 123000)
