# testsuite/feature/query/typed_column/test_enum_capability_contracts.py
"""What a backend says about the generic ``enum`` type.

The core has an ``EnumType`` and no backend implemented a formatter for it, so
a model declaring an enumerated field failed everywhere. Two things have to
hold afterwards, and they pull in opposite directions:

* A backend that can render it must say so. Claiming support without a
  formatter, or staying silent about a type the backend renders natively, both
  leave the caller to guess.
* A backend that cannot must name a substitute it *can* render. A suggestion
  pointing at a type the dialect has no formatter for is no suggestion: the
  swap fails the same way.

Neither set may overlap, because a type in both is one of the two a lie.
"""

# testsuite/feature/query/typed_column/test_enum_capability_contracts.py
import pytest

from rhosocial.activerecord.backend.expression.types import EnumType
from rhosocial.activerecord.testsuite.feature.query.typed_column.column_helpers import (
    supported_concepts,
)


@pytest.fixture
def dialect(json_user_fixture):
    """The dialect under test, taken from a provider-configured model.

    The same source as the other contracts here: ``__backend__`` is the
    instance the provider configured and needs no connection, while
    ``Model.backend()`` resolves the currently active backend and raises on a
    shard with no live connection. The model arrives as a direct argument
    because ``getfixturevalue`` cannot be combined with parametrisation.
    """
    return json_user_fixture.__backend__.dialect


def _renderable(dialect) -> set:
    """The generic type names this dialect can actually render."""
    return supported_concepts(dialect)


def _suggested(dialect) -> dict:
    return dialect.suggest_substitute_types().mapping or {}


def _substitute(dialect, concept):
    """The class suggested for *concept*, or None when nothing is suggested."""
    entry = _suggested(dialect).get(concept)
    return None if entry is None else entry.value


def test_supported_and_suggested_are_disjoint(dialect):
    """A name in both is one of the two being a lie."""
    overlap = sorted(_renderable(dialect) & set(_suggested(dialect)))
    assert not overlap, (
        f"{dialect.name} both renders and suggests a substitute for {overlap}; "
        f"a suggestion exists for a type the dialect cannot render"
    )


def test_an_advertised_enum_really_renders(dialect):
    """the format_data_type_* family is read as a promise about DDL generation."""
    if "enum" not in _renderable(dialect):
        pytest.skip(f"{dialect.name} does not advertise the generic enum type")
    sql, _ = dialect.format_data_type(EnumType(dialect, values=["a", "b"]))
    assert sql, f"{dialect.name} advertised enum and rendered nothing"


def test_an_advertised_enum_lists_its_values(dialect):
    """The values are the whole point; a bare ENUM() has lost them."""
    if "enum" not in _renderable(dialect):
        pytest.skip(f"{dialect.name} does not advertise the generic enum type")
    sql, _ = dialect.format_data_type(EnumType(dialect, values=["draft", "live"]))
    assert "draft" in sql and "live" in sql, sql


def test_a_suggested_substitute_is_renderable_here(dialect):
    """The suggestion is the only route forward, so it has to work.

    SQL Server suggested EnumType for enum, which is the type it cannot
    render: swapping one for the other failed identically and the caller was
    sent round in circles with what looked like advice.
    """
    substitute = _substitute(dialect, "enum")
    if substitute is None:
        pytest.skip(f"{dialect.name} suggests nothing for enum")
    assert substitute is not EnumType, (
        f"{dialect.name} suggests EnumType for enum, which it cannot render"
    )
    assert "enum" not in _renderable(dialect) or substitute is not EnumType


def test_a_substitute_is_dispatchable_here(dialect):
    """The substitute needs a formatter on this dialect.

    Checked on the class rather than an instance, because a substitute is
    allowed to need arguments: PostgreSQL's enum is a named type created by
    CREATE TYPE, so its column type cannot be constructed without a name, and
    MySQL's needs its values. Neither is a defect; what has to hold is that
    the class dispatches to something this dialect implements.
    """
    substitute = _substitute(dialect, "enum")
    if substitute is None:
        pytest.skip(f"{dialect.name} suggests nothing for enum")
    dispatch = getattr(dialect, f"format_data_type_{substitute.name}", None)
    assert dispatch is not None, (
        f"{dialect.name} suggests {substitute.__name__} but has no "
        f"format_data_type_{substitute.name}, so the advice cannot be taken"
    )
    assert substitute.name in _renderable(dialect) or dispatch is not None


def test_refusing_an_enum_names_the_substitute(dialect):
    """The message is the only place the answer reaches a caller."""
    substitute = _substitute(dialect, "enum")
    if substitute is None or "enum" in _renderable(dialect):
        pytest.skip(f"{dialect.name} does not refuse the generic enum type")
    with pytest.raises(TypeError) as excinfo:
        dialect.format_data_type(EnumType(dialect, values=["a"]))
    assert substitute.__name__ in str(excinfo.value), (
        f"{dialect.name} refuses enum without naming {substitute.__name__}: "
        f"{excinfo.value}"
    )
