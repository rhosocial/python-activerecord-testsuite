# src/rhosocial/activerecord/testsuite/feature/query/typed_column/test_typed_column_contracts.py
"""Type-narrowed columns must behave identically on every backend.

The point of narrowing a column by its field's Python annotation is that the
*same model code* behaves the same everywhere. A backend that renamed a class,
returned a different base, or rendered different SQL would break that
promise while still passing its own dialect tests, so these contracts run
against every backend.

Nothing here needs a live database: every assertion is on the expression tree
or on SQL produced from a dialect that was never connected to.

Two contracts, not one
----------------------
Which column class an annotation means is the **backend's answer** (through
the ``ColumnTypeSuggestionSupport`` tables), so "the class is backend-independent" holds
only for explicit declarations:

* an **explicit** ``UseColumnType(SomeColumn)`` is backend-independent by
  contract -- naming a class is a statement about operations, and the
  operations are the same everywhere. A backend that disagreed here would be
  changing what a column class *means*, which the typed_column contracts
  forbid everywhere;
* **inference** is per backend. Each dialect's ``suggest_column_types()`` is
  the authority, and what the selection builds must equal that table's answer
  for the annotation. A backend that suggests ``ArrayColumn`` for ``list``
  where another suggests ``JSONColumn`` is not breaking a contract -- it is
  reporting a real difference in what those servers can do.

The inference cases below use *exact* table keys (``str`` is the ``str``
entry), so comparing against the table by key does not restate the
normalisation rules.
"""

# src/rhosocial/activerecord/testsuite/feature/query/typed_column/test_typed_column_contracts.py
import datetime
import decimal
import uuid
from typing import Any, Optional

import pytest

from rhosocial.activerecord.backend.expression import (
    ArrayColumn,
    BinaryColumn,
    BooleanColumn,
    Column,
    ColumnBase,
    ComparisonPredicate,
    InPredicate,
    IsNullPredicate,
    Parameter,
    TimestampColumn,
    IntegerColumn,
    JSONColumn,
    NumericColumn,
    StringColumn,
    UUIDColumn,
    create_json_path,
)
from rhosocial.activerecord.base.fields import UseColumnType

from rhosocial.activerecord.testsuite.feature.query.typed_column.column_helpers import (
    build_column,
)


def _class_or_skip(dialect, annotation, column_name):
    """The class this dialect answers for *annotation*, or a skip when it refuses.

    ``None`` is a legitimate answer -- the backend genuinely has no column for
    the value, and the field needs an explicit declaration -- so a test about
    the class *surface* skips rather than fails. A *missing* key is different:
    that is an omission, whatever the reason, and it fails here.

    The annotation is used as an exact table key (``str`` is the ``str``
    entry); these callers pass the very types the table is keyed by.
    """
    table = dialect.suggest_column_types().table
    assert annotation in table, (
        f"{type(dialect).__name__}.suggest_column_types().table does not answer "
        f"for {annotation!r}; every common entry must be answered (see "
        f"test_protocol_guarantees.py)."
    )
    if table[annotation].value is None:
        pytest.skip(f"{type(dialect).__name__} reports no column class for {annotation!r}")
    return build_column(dialect, column_name, annotation)


def _offers(column, apply):
    """Whether *apply* produces a node rather than refusing.

    A refusal reaches the caller two ways and both are legitimate: the
    package declares it (``NotANumberMixin`` owns ``__add__`` only to raise an
    ``AttributeError`` naming the operator) or the interpreter raises
    ``TypeError`` because the type never had the operator. Neither produces a
    value, which is what "does not offer this" means.
    """
    try:
        apply(column)
    except (AttributeError, TypeError):
        return False
    return True


def _assert_refused(column, label, apply):
    """Assert *column* does not offer *label*, naming what it did instead."""
    assert not _offers(column, apply), (
        f"{type(column).__name__} offered {label!r}, which its type does not support"
    )


# ---------------------------------------------------------------------------
# Contract 1: an explicit declaration is backend-independent
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "annotation, column_class",
    [
        (str, StringColumn),
        (int, IntegerColumn),
        (dict, JSONColumn),
        (list, ArrayColumn),
        (uuid.UUID, UUIDColumn),
        (datetime.datetime, TimestampColumn),
    ],
    ids=lambda v: getattr(v, "__name__", str(v)),
)
def test_an_explicit_declaration_is_the_same_class_everywhere(dialect, annotation, column_class):
    """``UseColumnType(X)`` means ``X`` on every backend, whatever the annotation.

    This is the contract that makes a model portable, and it survives the move
    of inference onto the backend's tables: naming a class says which operations
    the value carries, and those are the same on every backend. A backend that
    answered anything else here would be redefining a column class rather than
    reporting what it can do -- and the annotation is deliberately *not* the one
    the class belongs to, so nothing about the backend's table can leak into the
    answer.
    """
    declared = UseColumnType(column_class)
    assert type(build_column(dialect, "f", annotation, column_type=declared)) is column_class


def test_a_declaration_overrides_an_annotation_the_backend_cannot_place(dialect):
    """The escape hatch works even where the backend's own answer is absent.

    Declaring is the route past a table answering ``None``, so it has to reach
    resolution before the table is consulted -- which is also what makes it
    usable for a backend that has no native column for the annotation.
    """
    declared = UseColumnType(JSONColumn)
    assert type(build_column(dialect, "f", dict, column_type=declared)) is JSONColumn


# ---------------------------------------------------------------------------
# Contract 2: inference follows this backend's own table
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "annotation",
    [
        str,
        int,
        float,
        decimal.Decimal,
        bool,
        bytes,
        dict,
        list,
        datetime.datetime,
        datetime.date,
        uuid.UUID,
    ],
    ids=lambda v: getattr(v, "__name__", str(v)),
)
def test_inference_matches_this_backends_own_table(dialect, annotation):
    """What a model builds is what this dialect's table says, not a fixed class.

    The assertion is table-relative on purpose. Pinning each annotation to one
    class across all backends was the old contract, and it was wrong: seven
    backends carry ``list`` as a JSON document while PostgreSQL has a real array
    type, and both are correct answers to "what can this value do here". What is
    *not* negotiable is that the selection and the table agree -- otherwise the
    table is documentation rather than the source of the answer.
    """
    table = dialect.suggest_column_types().table
    assert annotation in table, (
        f"{type(dialect).__name__}.suggest_column_types().table does not answer "
        f"for {annotation!r}; every common entry must be answered (see "
        f"test_protocol_guarantees.py)."
    )

    expected = table[annotation].value
    if expected is None:
        pytest.skip(f"{type(dialect).__name__} reports no column class for {annotation!r}")

    assert type(build_column(dialect, "f", annotation)) is expected


@pytest.mark.parametrize("annotation", [Optional[str], Optional[dict], Optional[int]])
def test_optional_is_transparent(dialect, annotation):
    """``Optional[T]`` must resolve exactly as ``T`` does on this backend.

    Compared against the same dialect's own answer for ``T`` rather than against
    a class, for the same reason the inference contract above is: the answer may
    legitimately vary by backend, and what must not vary is the *effect* of
    wrapping the annotation in ``Optional``.
    """
    inner = {
        Optional[str]: str,
        Optional[dict]: dict,
        Optional[int]: int,
    }[annotation]
    resolved = _class_or_skip(dialect, inner, "f")
    assert type(build_column(dialect, "f", annotation)) is type(resolved)


@pytest.mark.parametrize(
    "column_class",
    [
        Column,
        StringColumn,
        NumericColumn,
        TimestampColumn,
        BooleanColumn,
        BinaryColumn,
        UUIDColumn,
        JSONColumn,
        ArrayColumn,
    ],
    ids=lambda c: c.__name__,
)
def test_every_column_class_shares_one_base(dialect, column_class):
    """The eight isinstance() consumers test for ColumnBase, so all must match.

    A class that slipped out of the hierarchy would be silently rejected by
    whichever consumer met it first — a RETURNING clause, an UPDATE SET, an
    upsert — and the symptom would look like an unrelated backend bug.
    """
    assert isinstance(column_class(dialect, "c"), ColumnBase)


def test_the_bare_column_offers_no_operation(dialect):
    """The hand-built ``Column`` is a reference, and it promises nothing.

    Nothing established what it holds, so there is no operation it can offer
    that the database is guaranteed to accept. The operations live on the typed
    classes; a caller holding a bare column name builds its predicate
    explicitly instead -- ``ComparisonPredicate``, ``InPredicate``,
    ``IsNullPredicate`` -- and those ask the *dialect* for the SQL, so they work
    on any column.

    The failure this replaces is the reason the contract is stated as an
    absence. ``==`` is not overridden, so ``Column(...) == 1`` does not raise:
    it answers Python's identity ``False``, and a query built on that filters on
    nothing while looking entirely healthy.
    """
    col = Column(dialect, "anything")
    for operation in ("like", "ilike", "in_", "between", "is_true", "json_path", "__add__", "__mul__"):
        assert not hasattr(col, operation), f"Column grew {operation}"

    assert (col == Column(dialect, "anything")) is False, "identity comparison, not SQL"
    assert (col == 1) is False, "identity comparison, not SQL"

    # What it *does* keep is the shared reference surface: naming a column needs
    # no type, and neither does rendering one.
    assert Column.__mro__[1] is ColumnBase
    for operation in ("as_", "is_null", "is_not_null", "cast"):
        assert hasattr(col, operation), f"Column lost {operation}"

    # ...and a model that declares it gets it, narrow nothing implied.
    declared = build_column(dialect, "anything", Any, column_type=UseColumnType(Column))
    assert type(declared) is Column


def test_a_bare_column_still_takes_an_explicit_predicate(dialect):
    """The replacement path: the query layer builds the predicate, the column only names it.

    This is what callers of the old ``Column(...) == 1`` sugar write now, and it
    is why retiring the sugar costs nothing: the predicate needs the dialect,
    not a capability on the column, so it renders for any column.
    """
    col = Column(dialect, "status")
    ident = dialect.format_identifier("status")
    ph = dialect.get_parameter_placeholder()
    assert ComparisonPredicate(dialect, "=", col, Parameter(dialect, "active")).to_sql() == (
        f"{ident} = {ph}", ("active",)
    )
    assert InPredicate(dialect, col, Parameter(dialect, ("open", "paid"))).to_sql() == (
        f"{ident} IN ({ph}, {ph})",
        ("open", "paid"),
    )
    assert IsNullPredicate(dialect, col).to_sql() == (f"{ident} IS NULL", ())


def test_narrowing_actually_narrows(dialect):
    """The narrowed classes must not leak operations they cannot support.

    Built through the backend's own table, so this also says the operations
    follow from the class the backend chose rather than from the annotation: a
    backend that suggests ``StringColumn`` for an ``int`` field would offer
    ``like()`` on it, and that is a fact about the pairing, not about this
    contract.

    The refusal is asserted by *performing* the operation, not by asking
    ``hasattr``: a family that declares its refusal (``NotANumberMixin``
    exists to say "+" does not apply) owns an ``__add__`` that raises, so
    ``hasattr`` answers True for a class that refuses arithmetic. What the
    caller can rely on is that the operation does not produce a node --
    either the package raises ``AttributeError`` with a message or the
    interpreter raises ``TypeError`` itself.
    """
    string_column = _class_or_skip(dialect, str, "s")
    assert hasattr(string_column, "like")
    _assert_refused(string_column, "+", lambda c: c + 1)

    integer_column = _class_or_skip(dialect, int, "n")
    assert _offers(integer_column, lambda c: c + 1)
    _assert_refused(integer_column, "like", lambda c: c.like("%a%"))

    json_column = _class_or_skip(dialect, dict, "j")
    assert hasattr(json_column, "json_path")
    _assert_refused(json_column, "like", lambda c: c.like("%a%"))
    _assert_refused(json_column, "+", lambda c: c + 1)


# ---------------------------------------------------------------------------
# Rendering is unchanged by narrowing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "column_class",
    [
        Column,
        StringColumn,
        NumericColumn,
        TimestampColumn,
        BooleanColumn,
        BinaryColumn,
        UUIDColumn,
        JSONColumn,
        ArrayColumn,
    ],
    ids=lambda c: c.__name__,
)
def test_rendering_is_identical_across_column_classes(dialect, column_class):
    """Narrowing changed the API surface, not the SQL.

    Compared against a plain Column on the same dialect rather than against a
    hardcoded string: how a backend qualifies a name is its own business, and
    BigQuery renders a path as one quoted identifier where most render three.
    The invariant under test is that the typed layers render exactly what the
    untyped one does.
    """
    typed = column_class(dialect, "settings", table="t", schema_name="s")
    plain = Column(dialect, "settings", table="t", schema_name="s")
    assert typed.to_sql() == plain.to_sql()


def test_qualified_and_aliased_forms(dialect):
    ident = dialect.format_identifier
    assert Column(dialect, "c").to_sql() == (ident("c"), ())
    assert Column(dialect, "c", table="t").to_sql() == (
        f'{ident("t")}.{ident("c")}',
        (),
    )
    assert Column(dialect, "c", alias="a").to_sql() == (
        f'{ident("c")} AS {ident("a")}',
        (),
    )


# ---------------------------------------------------------------------------
# JSON path building is one shared implementation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "keys, expected",
    [
        (("a",), "$.a"),
        (("a", "b"), "$.a.b"),
        (("tags", 0), "$.tags[0]"),
        (("a", 0, "b"), "$.a[0].b"),
        (("tags", "[0]"), "$.tags[0]"),
    ],
    ids=lambda v: str(v),
)
def test_json_path_is_built_the_same_everywhere(keys, expected):
    """Path syntax must not vary per backend — it is one function."""
    assert create_json_path(*keys) == expected


def test_int_index_and_str_key_stay_distinct():
    """``"0"`` names a key; only an int is an index.

    ``$.tags.0`` matches nothing, so the distinction rides on the type rather
    than the spelling.
    """
    assert create_json_path("tags", "0") == "$.tags.0"
    assert create_json_path("tags", 0) == "$.tags[0]"


def test_bool_is_rejected_as_a_path_segment():
    """bool subclasses int, so True would silently become index 1."""
    with pytest.raises(TypeError, match="bool"):
        create_json_path("a", True)


def test_json_chaining_does_not_renest_the_path(dialect):
    """Chaining accumulates into one path per step, never ``$``-anchored again.

    Re-anchoring would make ``col.json_value("a").json_value("b")`` read
    ``b`` from the document root instead of from ``a``.
    """
    from rhosocial.activerecord.backend.expression.functions.advanced_functions import JSONDocumentValue

    col = _class_or_skip(dialect, dict, "settings")
    first = col.json_value("a")
    second = first.json_value("b")
    # A second ``json_value`` must operate on the *previous result node*, not
    # re-anchor at the source column. Check the expression tree rather than the
    # rendered SQL: dialects spell JSON paths differently (inline ``$.a`` in
    # SQL, a bound jsonpath parameter, or nested JSON_QUERY calls), but the
    # chaining structure is identical everywhere.
    assert isinstance(second, JSONDocumentValue)
    assert isinstance(second.column, JSONDocumentValue)
    assert second.column is first
    assert first.path == create_json_path("a")
    assert second.path == create_json_path("b")
