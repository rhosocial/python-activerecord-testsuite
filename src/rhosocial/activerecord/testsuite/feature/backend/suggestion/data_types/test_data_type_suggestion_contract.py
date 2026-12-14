# src/rhosocial/activerecord/testsuite/feature/backend/suggestion/data_types/test_data_type_suggestion_contract.py
"""The suggested-data-type tables: the framework's promise, and the backend's own.

Two tables sit behind a bare field's declaration:

* ``suggest_data_types()`` answers the framework's closed list of modelled
  Python types (``FRAMEWORK_PYTHON_TYPES``). The promise is that a field which
  writes only a Python type always has a declaration, so every entry is
  answered with a ``DataType`` the dialect can spell -- a refusal is not an
  answer here.
* ``suggest_specific_data_types()`` answers the backend's **own** value classes
  (a hstore, an SDO geometry, an interval wrapper). Its key space is the
  backend's, which is why it may not overlap the framework list: an overlap
  would make "the framework answers this" and "this backend answers this"
  indistinguishable at the call site.

Each call returns a fresh table: the values are the dialect's read-only
templates, and a caller binds a rendering on a copy of the entry it uses.

The third obligation for a specific entry -- that its key has an adapter, so a
written value comes back -- is asserted in the backend's own suite, where the
adapter registry is reachable from a backend fixture.
"""

import importlib
from typing import Any

import pytest
from rhosocial.activerecord.base.framework_types import FRAMEWORK_PYTHON_TYPES
from rhosocial.activerecord.backend.suggestion import (
    DataAdapterSuggestion,
    DataTypeEntry,
    DataTypeRequest,
    DataTypeSuggestion,
    SpecificDataTypeRequest,
    SpecificDataTypeSuggestion,
    SubstituteTypeRequest,
    SubstituteTypeSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    resolve_data_types,
    resolve_specific_data_types,
    resolve_substitute_types,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    DataAdapterSuggestionSupport,
    DataTypeSuggestionSupport,
)


def _resolution(dialect, request):
    if isinstance(request, DataTypeRequest):
        return resolve_data_types(dialect, request)
    if isinstance(request, SpecificDataTypeRequest):
        return resolve_specific_data_types(dialect, request)
    return resolve_substitute_types(dialect, request)


def test_every_framework_type_is_answered(ddl_dialect):
    """A hole is a lie told to the model layer, so the list is walked, not read."""
    resolution = _resolution(ddl_dialect, DataTypeRequest())
    if not resolution.implemented:
        pytest.skip("dialect has no data-type suggestion protocol")
    table = resolution.answer.table
    missing = [entry for entry in FRAMEWORK_PYTHON_TYPES if entry not in table]

    assert not missing, (
        f"{type(ddl_dialect).__name__}.suggest_data_types().table leaves "
        f"{len(missing)} framework-modelled type(s) unanswered: "
        f"{[getattr(entry, '__name__', entry) for entry in missing]}. "
        f"Answer each with a DataType the dialect renders."
    )


def test_no_framework_type_is_left_without_a_declaration(ddl_dialect):
    """A suggestion is what a bare field gets; a refusal would take the table
    away from the caller rather than state a limitation."""
    resolution = _resolution(ddl_dialect, DataTypeRequest())
    if not resolution.implemented:
        pytest.skip("dialect has no data-type suggestion protocol")
    unanswered = [
        getattr(entry, "__name__", entry)
        for entry, item in resolution.answer.table.items()
        if item.value is None
    ]

    assert unanswered == [], (
        f"{type(ddl_dialect).__name__} refuses {unanswered}; a bare field "
        f"must still have a declaration here (a precise spelling is UseSqlType's job)."
    )


def test_every_suggested_declaration_renders(ddl_dialect):
    """A suggestion the renderer cannot keep is worse than none: the caller
    finds out at CREATE TABLE instead of here."""
    resolution = _resolution(ddl_dialect, DataTypeRequest())
    if not resolution.implemented:
        pytest.skip("dialect has no data-type suggestion protocol")
    for item in resolution.answer.table.values():
        if item.value is None:
            continue  # covered by the previous contract, not by this one
        ddl_dialect.format_data_type(item.value)


def test_each_call_returns_a_new_table(ddl_dialect):
    resolution = _resolution(ddl_dialect, DataTypeRequest())
    if not resolution.implemented:
        pytest.skip("dialect has no data-type suggestion protocol")
    first = resolution.answer.table
    second = _resolution(ddl_dialect, DataTypeRequest()).answer.table

    assert first is not second
    assert first == second


def test_the_specific_table_is_disjoint_from_the_framework_list(ddl_dialect):
    """The backend's own keys are its own; the framework list is not theirs to
    answer again."""
    resolution = _resolution(ddl_dialect, SpecificDataTypeRequest())
    if not resolution.implemented:
        pytest.skip("dialect has no data-type suggestion protocol")
    specifics: Any = resolution.answer.table

    assert set(specifics).isdisjoint(set(FRAMEWORK_PYTHON_TYPES))


def test_every_specific_answer_is_a_renderable_declaration(ddl_dialect):
    resolution = _resolution(ddl_dialect, SpecificDataTypeRequest())
    if not resolution.implemented:
        pytest.skip("dialect has no data-type suggestion protocol")
    for entry, item in resolution.answer.table.items():
        assert item.value is not None, (
            f"{type(ddl_dialect).__name__} declares {getattr(entry, '__name__', entry)!r} "
            f"as an own value class but suggests no declaration for it"
        )
        ddl_dialect.format_data_type(item.value)


def test_the_specific_table_is_consistent_across_calls(ddl_dialect):
    resolution = _resolution(ddl_dialect, SpecificDataTypeRequest())
    if not resolution.implemented:
        pytest.skip("dialect has no data-type suggestion protocol")
    first = resolution.answer.table
    second = _resolution(ddl_dialect, SpecificDataTypeRequest()).answer.table

    assert first is not second
    assert first == second


def test_the_substitute_mapping_is_explicit(ddl_dialect):
    resolution = _resolution(ddl_dialect, SubstituteTypeRequest())
    if not resolution.implemented:
        pytest.skip("dialect has no data-type suggestion protocol")
    answer = resolution.answer
    assert isinstance(answer, SubstituteTypeSuggestion)
    for concept, item in answer.mapping.items():
        assert item.concept == concept
        if item.value is None:
            assert item.status is SuggestionAnswerStatus.REFUSED
            assert item.alternatives
            assert item.reason
        else:
            assert item.status is SuggestionAnswerStatus.SATISFIED
            assert item.state is SuggestionValueState.VALUED


# ---------------------------------------------------------------------------
# Where the answers live. Every suggestion answer belongs to one fixed
# namespace -- ``...backend.impl.<name>.suggestion`` -- and each method to the
# module named after its family. ``impl.<name>`` is read from the object's
# class, never spelled out, so the same contract runs on every backend.
# ---------------------------------------------------------------------------

_SUGGESTION_MODULES = (
    "column_type_suggestion",
    "specific_column_type_suggestion",
    "data_adapter_suggestion",
    "specific_data_adapter_suggestion",
    "substitute_type_suggestion",
    "data_type_suggestion",
    "specific_data_type_suggestion",
)


def _impl_package(obj: Any) -> str:
    """The ``...backend.impl.<name>`` package that defines ``obj``'s class."""
    module = type(obj).__module__
    parts = module.split(".")
    if "impl" not in parts or parts.index("impl") + 1 >= len(parts):
        pytest.fail(
            f"{type(obj).__name__} is defined in {module!r}, which is not inside a "
            f"backend's ``impl.<name>`` package, so its suggestion modules have no "
            f"fixed address to check."
        )
    return ".".join(parts[: parts.index("impl") + 2])


def _suggestion_package(obj: Any) -> str:
    return f"{_impl_package(obj)}.suggestion"


def test_the_seven_suggestion_modules_exist(ddl_dialect):
    """The seven answers sit in their own modules, all under the one namespace."""
    package = _suggestion_package(ddl_dialect)
    missing = []
    for name in _SUGGESTION_MODULES:
        module_name = f"{package}.{name}"
        try:
            importlib.import_module(module_name)
        except ImportError as exc:
            missing.append(f"{module_name} ({exc})")
    assert missing == [], (
        f"{type(ddl_dialect).__name__}'s suggestion answers are not laid out in "
        f"the fixed namespace {package}: {missing}."
    )


def test_column_type_methods_live_in_the_suggestion_package(ddl_dialect):
    if not isinstance(ddl_dialect, DataTypeSuggestionSupport):
        pass
    from rhosocial.activerecord.backend.suggestion.protocols import (
        ColumnTypeSuggestionSupport,
    )

    if not isinstance(ddl_dialect, ColumnTypeSuggestionSupport):
        pytest.skip("dialect has no column-type suggestion protocol")
    package = _suggestion_package(ddl_dialect)
    expected = {
        "suggest_column_types": f"{package}.column_type_suggestion",
        "suggest_specific_column_types": f"{package}.specific_column_type_suggestion",
    }
    methods = {
        "suggest_column_types": type(ddl_dialect).suggest_column_types,
        "suggest_specific_column_types": type(ddl_dialect).suggest_specific_column_types,
    }
    misplaced = {
        name: method.__module__
        for name, method in methods.items()
        if method.__module__ != expected[name]
    }
    assert not misplaced, (
        f"{type(ddl_dialect).__name__} answers column-type suggestions outside "
        f"their owning modules: {misplaced}. Each family keeps its own module "
        f"in {package}."
    )


def test_substitute_type_method_lives_in_the_suggestion_package(ddl_dialect):
    if not isinstance(ddl_dialect, DataTypeSuggestionSupport):
        pytest.skip("dialect has no data-type suggestion protocol")
    expected = f"{_suggestion_package(ddl_dialect)}.substitute_type_suggestion"
    module = type(ddl_dialect).suggest_substitute_types.__module__
    assert module == expected, (
        f"{type(ddl_dialect).__name__}.suggest_substitute_types is defined in "
        f"{module}, not {expected}; the substitute answer belongs with the "
        f"other suggestion values."
    )


def test_data_type_methods_live_in_their_suggestion_modules(ddl_dialect):
    if not isinstance(ddl_dialect, DataTypeSuggestionSupport):
        pytest.skip("dialect has no data-type suggestion protocol")
    package = _suggestion_package(ddl_dialect)
    expected = {
        "suggest_data_types": f"{package}.data_type_suggestion",
        "suggest_specific_data_types": f"{package}.specific_data_type_suggestion",
    }
    methods = {
        "suggest_data_types": type(ddl_dialect).suggest_data_types,
        "suggest_specific_data_types": type(ddl_dialect).suggest_specific_data_types,
    }
    misplaced = {
        name: method.__module__
        for name, method in methods.items()
        if method.__module__ != expected[name]
    }
    assert not misplaced, (
        f"{type(ddl_dialect).__name__} answers data-type suggestions outside "
        f"their owning modules: {misplaced}. Each family keeps its own module "
        f"in {package}."
    )


def test_adapter_methods_live_in_their_suggestion_modules(database):
    backend = database
    if not isinstance(backend, DataAdapterSuggestionSupport):
        pytest.skip("backend has no data-adapter suggestion protocol")
    package = _suggestion_package(backend)
    expected = {
        "suggest_data_adapters": f"{package}.data_adapter_suggestion",
        "suggest_specific_data_adapters": f"{package}.specific_data_adapter_suggestion",
    }
    methods = {
        "suggest_data_adapters": type(backend).suggest_data_adapters,
        "suggest_specific_data_adapters": type(backend).suggest_specific_data_adapters,
    }
    misplaced = {
        name: method.__module__
        for name, method in methods.items()
        if method.__module__ != expected[name]
    }
    assert not misplaced, (
        f"{type(backend).__name__} answers adapter suggestions outside their "
        f"owning modules: {misplaced}. Each family keeps its own module in "
        f"{package}."
    )


def test_suggestions_return_core_dataclasses_and_fresh_tables(ddl_dialect, database):
    """Each answer is the core value object, and the table it carries is the
    caller's own: two calls are equal but never the same dict."""
    checks: Any = []
    if isinstance(ddl_dialect, DataTypeSuggestionSupport):
        checks += [
            ("suggest_data_types", DataTypeRequest, "table"),
            ("suggest_specific_data_types", SpecificDataTypeRequest, "table"),
            ("suggest_substitute_types", SubstituteTypeRequest, "mapping"),
        ]
    if isinstance(database, DataAdapterSuggestionSupport):
        from rhosocial.activerecord.backend.suggestion import DataAdapterRequest

        checks += [
            ("suggest_data_adapters", DataAdapterRequest, "table"),
        ]

    for name, request, payload_name in checks:
        suggest = getattr(ddl_dialect, name, None) or getattr(database, name)
        first = suggest(request)
        second = suggest(request)
        assert isinstance(first, (DataTypeSuggestion, SpecificDataTypeSuggestion,
                                   SubstituteTypeSuggestion, DataAdapterSuggestion))
        first_payload = getattr(first, payload_name)
        second_payload = getattr(second, payload_name)
        assert isinstance(first_payload, dict)
        assert first_payload == second_payload
        assert first_payload is not second_payload
        probe = "__contract_probe__"
        try:
            first_payload[probe] = None
            third = getattr(suggest(request), payload_name)
            assert probe not in third
        finally:
            first_payload.pop(probe, None)
