# src/rhosocial/activerecord/testsuite/feature/query/order_by_nulls/conftest.py
"""L2 fixtures for the ORDER BY NULLS ordering contract.

One table with a nullable score column and a name tiebreaker. The group
verifies three things: the engine's default NULL placement when none is
requested, explicit NULLS FIRST/LAST when supported, and refusal when not.
"""

from typing import ClassVar, Optional

try:
    from typing import Annotated
except ImportError:  # Python 3.8
    from typing_extensions import Annotated

import pytest

from rhosocial.activerecord.backend.expression import ColumnConstraint, ColumnDefinition
from rhosocial.activerecord.backend.expression.statements import ColumnPrimaryKeyConstraint
from rhosocial.activerecord.backend.expression.types import IntegerType, VarCharType
from rhosocial.activerecord.backend.options import ExecutionOptions
from rhosocial.activerecord.backend.schema import StatementType
from rhosocial.activerecord.backend.suggestion import column_parts
from rhosocial.activerecord.base.field_proxy import FieldProxy
from rhosocial.activerecord.base.fields import UseSqlType
from rhosocial.activerecord.field import IntegerPKMixin
from rhosocial.activerecord.model import ActiveRecord, AsyncActiveRecord
from rhosocial.activerecord.testsuite.feature.basic.fixtures.operations import (
    Operation,
    TableFixture,
    required,
)
from rhosocial.activerecord.testsuite.pytest_plugin import Declaration
from rhosocial.activerecord.testsuite.utils.schema_setup import (
    adapt_model_fixtures,
    create_tables_once,
    reset_tables_for_test,
)

DECLARATION = Declaration(
    uses_database=True,
    parallel=True,
    purpose="NULL ordering in ORDER BY follows the dialect capability and default",
    passes_means="default/explicit NULL placement is correct, or explicitly refused",
    fails_means="NULL rows land in the wrong place, or unsupported syntax is emulated",
)

DDL = ExecutionOptions(stmt_type=StatementType.DDL)
TABLE = "order_null_rows"
_NAME_LEN = 64


class OrderNullRow(IntegerPKMixin, ActiveRecord):
    @classmethod
    def table_name(cls):
        return TABLE

    c: ClassVar[FieldProxy] = FieldProxy()

    name: str = ""
    score: Optional[int] = None


class AsyncOrderNullRow(IntegerPKMixin, AsyncActiveRecord):
    @classmethod
    def table_name(cls):
        return TABLE

    c: ClassVar[FieldProxy] = FieldProxy()

    name: str = ""
    score: Optional[int] = None


_OPS = (Operation("create_table"), Operation("insert"), Operation("drop_table"))


def _columns(dialect):
    id_type, id_attributes = column_parts(dialect, IntegerType(dialect))
    return [
        ColumnDefinition(
            dialect,
            "id",
            id_type,
            constraints=[
                ColumnConstraint(dialect, branch=ColumnPrimaryKeyConstraint(dialect)),
                *required(dialect),
            ],
            attributes=id_attributes,
        ),
        ColumnDefinition(dialect, "name", VarCharType(dialect, _NAME_LEN), constraints=required(dialect)),
        ColumnDefinition(dialect, "score", IntegerType(dialect)),
    ]


FIXTURES = (
    TableFixture(table=TABLE, source=OrderNullRow, operations=_OPS, columns=_columns),
)


@pytest.fixture(scope="session")
def database_config(backend_scenario):
    name = "test_query_order_by_nulls"
    return backend_scenario, backend_scenario.make_config(name), name


@pytest.fixture(scope="session")
def database(database_config):
    scenario, config, name = database_config
    scenario.reset_database(name)
    backend = scenario.backend_class(connection_config=config)
    backend.connect()
    backend.introspect_and_adapt()
    yield backend
    backend.disconnect()


@pytest.fixture(scope="session")
def session_tables(database):
    fixtures = adapt_model_fixtures(database, FIXTURES)
    teardown = create_tables_once(database, fixtures, DDL)
    yield fixtures
    if teardown is not None:
        teardown()


@pytest.fixture(scope="function", autouse=True)
def schema(database, session_tables):
    teardown = reset_tables_for_test(database, session_tables, DDL)
    yield
    if teardown is not None:
        teardown()


@pytest.fixture(name="row_class")
def row_class(database_config):
    scenario, config, _name = database_config
    OrderNullRow.configure(config, scenario.backend_class)
    yield OrderNullRow
    OrderNullRow.backend().disconnect()


@pytest.fixture(name="async_row_class")
async def async_row_class(database_config):
    scenario, config, _name = database_config
    await AsyncOrderNullRow.configure(config, scenario.async_backend_class)
    yield AsyncOrderNullRow
    await AsyncOrderNullRow.backend().disconnect()