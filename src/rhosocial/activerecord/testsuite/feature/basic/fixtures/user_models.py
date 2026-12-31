# src/rhosocial/activerecord/testsuite/feature/basic/fixtures/models.py
"""
This file defines the generic ActiveRecord model classes used by the basic tests.

These models are "generic" because they define the data structure and validation
rules (using Pydantic), but they are not tied to any specific database backend.
The backend-specific provider is responsible for taking these classes and
configuring them with a live database connection at test time.
"""

import json  # Added import for json
from datetime import datetime
from decimal import Decimal
from typing import Optional, Type, Literal, Any, Dict, List

from pydantic import EmailStr, Field, field_validator, model_validator

from rhosocial.activerecord.backend.type_adapter import BaseSQLTypeAdapter
from rhosocial.activerecord.backend.expression import (
    BinaryExpression,
    Column,
    ColumnConstraint,
    ColumnDefinition,
    Parameter,
)
from rhosocial.activerecord.backend.expression.statements import (
    ColumnGeneratedConstraint,
    ColumnPrimaryKeyConstraint,
    GeneratedColumnType,
)
from rhosocial.activerecord.backend.suggestion import column_parts
from rhosocial.activerecord.base.fields import (
    UseAdapter,
    UseColumn,
    UseGeneratedColumn,
    UseSqlType,
)
from rhosocial.activerecord.model import ActiveRecord, AsyncActiveRecord
from rhosocial.activerecord.base.field_proxy import FieldProxy
from rhosocial.activerecord.backend.errors import ValidationError

# These mixins are assumed to be provided by the core `rhosocial-activerecord`
# package to handle common field behaviors like auto-incrementing IDs or timestamps.
from rhosocial.activerecord.field import DefaultTimestampMixin, IntegerPKMixin

try:
    from typing import Annotated, ClassVar
except ImportError:
    from typing_extensions import Annotated, ClassVar

from rhosocial.activerecord.backend.expression.types import (
    BooleanType,
    DoubleType,
    IntegerType,
    TextType,
    TimestampType,
    VarCharType,
)

from .annotations import SQL_NULLABLE
from .operations import Operation, TableFixture, nullable, required

# The composite-key models moved to their own group module; re-export them so
# existing importers of ``fixtures.models`` keep working.
from .composite_pk_models import (  # noqa: F401
    AsyncMappedOrderItem,
    AsyncOrder,
    AsyncOrderItem,
    AsyncStoreInventory,
    MappedOrderItem,
    Order,
    OrderItem,
    StoreInventory,
)

# --- model bodies (moved from models.py) -------------------------------


class User(IntegerPKMixin, DefaultTimestampMixin, ActiveRecord):
    """A standard User model for general CRUD operation testing."""

    @classmethod
    def table_name(cls):
        return "users"

    c: ClassVar[FieldProxy] = FieldProxy()

    # The IntegerPKMixin is expected to handle the `id` field.
    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    username: str
    email: EmailStr
    age: Optional[int] = Field(..., ge=0, le=100)
    balance: float = 0.0
    is_active: bool = True


class AsyncUser(IntegerPKMixin, DefaultTimestampMixin, AsyncActiveRecord):
    """A standard User model for general CRUD operation testing."""

    @classmethod
    def table_name(cls):
        return "users"

    c: ClassVar[FieldProxy] = FieldProxy()

    # The IntegerPKMixin is expected to handle the `id` field.
    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    username: str
    email: EmailStr
    age: Optional[int] = Field(..., ge=0, le=100)
    balance: float = 0.0
    is_active: bool = True


class ValidatedFieldUser(IntegerPKMixin, ActiveRecord):
    """
    A User model with specific, custom field validators to test the framework's
    validation handling.
    """

    @classmethod
    def table_name(cls):
        return "validated_field_users"

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    username: str
    email: EmailStr
    age: Optional[int] = None
    balance: Optional[float] = 0.0
    credit_score: int
    status: Annotated[
        Literal["active", "inactive", "banned", "pending", "suspended"],
        UseSqlType(TextType()),
    ] = "active"
    is_active: Optional[bool] = True

    @field_validator("username")
    def validate_username(cls, value):
        """A custom validator that rejects usernames containing '123'."""
        if "123" in value:
            # This test uses the framework's custom ValidationError, which is
            # distinct from pydantic.ValidationError.
            raise ValidationError("Username must not contain '123'.")
        return value

    @field_validator("credit_score")
    def validate_credit_score(cls, value):
        """A custom validator that ensures credit_score is within a specific range."""
        if not (0 <= value <= 800):
            raise ValidationError("Credit score must be between 0 and 800.")
        return value


class AsyncValidatedFieldUser(IntegerPKMixin, AsyncActiveRecord):
    """
    A User model with specific, custom field validators to test the framework's
    validation handling.
    """

    @classmethod
    def table_name(cls):
        return "validated_field_users"

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    username: str
    email: EmailStr
    age: Optional[int] = None
    balance: Optional[float] = 0.0
    credit_score: int
    status: Annotated[
        Literal["active", "inactive", "banned", "pending", "suspended"],
        UseSqlType(TextType()),
    ] = "active"
    is_active: Optional[bool] = True

    @field_validator("username")
    def validate_username(cls, value):
        """A custom validator that rejects usernames containing '123'."""
        if "123" in value:
            # This test uses the framework's custom ValidationError, which is
            # distinct from pydantic.ValidationError.
            raise ValidationError("Username must not contain '123'.")
        return value

    @field_validator("credit_score")
    def validate_credit_score(cls, value):
        """A custom validator that ensures credit_score is within a specific range."""
        if not (0 <= value <= 800):
            raise ValidationError("Credit score must be between 0 and 800.")
        return value


class ValidatedUser(IntegerPKMixin, ActiveRecord):
    """User model for validation testing"""

    @classmethod
    def table_name(cls):
        return "validated_users"

    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    age: Optional[int] = Field(None, ge=0, le=150)

    @field_validator("username")
    def validate_username(cls, v: str) -> str:
        # Custom username validation rules
        if len(v.strip()) != len(v):
            raise ValidationError("Username cannot have leading or trailing spaces")
        if not v.isalnum():
            raise ValidationError("Username must be alphanumeric")
        return v

    @classmethod
    def validate_record(cls, instance: "ValidatedUser") -> None:
        """Business rule validation"""
        if instance.age is not None and instance.age < 13:
            raise ValidationError("User must be at least 13 years old")


class AsyncValidatedUser(IntegerPKMixin, AsyncActiveRecord):
    """User model for validation testing"""

    @classmethod
    def table_name(cls):
        return "validated_users"

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    age: Optional[int] = Field(None, ge=0, le=150)

    @field_validator("username")
    def validate_username(cls, v: str) -> str:
        # Custom username validation rules
        if len(v.strip()) != len(v):
            raise ValidationError("Username cannot have leading or trailing spaces")
        if not v.isalnum():
            raise ValidationError("Username must be alphanumeric")
        return v

    @classmethod
    def validate_record(cls, instance) -> None:
        """Business rule validation"""
        if instance.age is not None and instance.age < 13:
            raise ValidationError("User must be at least 13 years old")


# Keep this mixin I/O-free: fields, validators, and the FieldProxy descriptor are shared by sync/async models.
# FieldProxy builds expressions from configured model metadata; concrete models still own table metadata and I/O bases.
class PydanticValidatedFieldsMixin:
    """Shared Pydantic fields and validators for sync/async contract tests."""

    c: ClassVar[FieldProxy] = FieldProxy()
    code: str = Field(
        ...,
        pattern=r"^[A-Z]{3}-\d{3}$",
        title="Validation code",
        description="Business code used by Pydantic compatibility tests.",
        json_schema_extra={"active_record_test": "pydantic-native"},
    )
    quantity: int = Field(..., ge=1, le=999)
    step_count: int = Field(..., gt=0, lt=100, multiple_of=5)
    price: Decimal = Field(..., ge=Decimal("0.01"))
    start_at: datetime
    end_at: datetime
    status: Annotated[
        Literal["draft", "active", "archived"],
        UseSqlType(TextType()),
    ] = "draft"
    normalized_name: str = Field(..., min_length=1, max_length=50)
    created_token: str = Field(default_factory=lambda: "generated-token")

    @field_validator("normalized_name")
    def normalize_name(cls, value: str) -> str:
        return value.strip().lower()

    @model_validator(mode="after")
    def validate_period(self):
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        return self


class MappedUser(DefaultTimestampMixin, ActiveRecord):
    __primary_key__ = "id"
    """User model with custom column name mappings for testing in basic feature."""

    @classmethod
    def table_name(cls):
        return "users"

    # Python field: user_id, Database column: id
    user_id: Annotated[Optional[int], UseSqlType(IntegerType()), UseColumn("id")] = None

    # Python field: user_name, Database column: username
    user_name: Annotated[str, UseColumn("username")]

    # Python field: email_address, Database column: email
    email_address: Annotated[str, UseColumn("email")]

    # Python field: creation_date, which maps to the 'created_at' column.
    # This overrides the `created_at` field from DefaultTimestampMixin.
    creation_date: Annotated[Optional[datetime], UseColumn("created_at")] = None


class AsyncMappedUser(DefaultTimestampMixin, AsyncActiveRecord):
    __primary_key__ = "id"
    """User model with custom column name mappings for testing in basic feature."""

    @classmethod
    def table_name(cls):
        return "users"

    c: ClassVar[FieldProxy] = FieldProxy()

    # Python field: user_id, Database column: id
    user_id: Annotated[Optional[int], UseSqlType(IntegerType()), UseColumn("id")] = None

    # Python field: user_name, Database column: username
    user_name: Annotated[str, UseColumn("username")]

    # Python field: email_address, Database column: email
    email_address: Annotated[str, UseColumn("email")]

    # Python field: creation_date, which maps to the 'created_at' column.
    # This overrides the `created_at` field from DefaultTimestampMixin.
    creation_date: Annotated[Optional[datetime], UseColumn("created_at")] = None


class MappedPost(DefaultTimestampMixin, ActiveRecord):
    __primary_key__ = "id"
    """Post model with custom column name mappings for testing in basic feature."""

    @classmethod
    def table_name(cls):
        return "posts"

    # Python field: post_id, Database column: id
    post_id: Annotated[Optional[int], UseSqlType(IntegerType()), UseColumn("id")] = None

    # Python field: author_id, Database column: author
    author_id: Annotated[int, UseColumn("author")]

    # Python field: post_title: Annotated[str, UseColumn("title")]
    post_title: Annotated[str, UseColumn("title")]

    # Python field: post_content: Annotated[str, UseColumn("content")]
    post_content: Annotated[str, UseColumn("content")]

    # Python field: publication_time, maps to 'published_at' column
    publication_time: Annotated[Optional[datetime], UseColumn("published_at")] = None

    # Python field: is_published, Database column: published
    is_published: Annotated[bool, UseColumn("published")]


class AsyncMappedPost(DefaultTimestampMixin, AsyncActiveRecord):
    __primary_key__ = "id"
    """Post model with custom column name mappings for testing in basic feature."""

    @classmethod
    def table_name(cls):
        return "posts"

    c: ClassVar[FieldProxy] = FieldProxy()

    # Python field: post_id, Database column: id
    post_id: Annotated[Optional[int], UseSqlType(IntegerType()), UseColumn("id")] = None

    # Python field: author_id, Database column: author
    author_id: Annotated[int, UseColumn("author")]

    # Python field: post_title: Annotated[str, UseColumn("title")]
    post_title: Annotated[str, UseColumn("title")]

    # Python field: post_content: Annotated[str, UseColumn("content")]
    post_content: Annotated[str, UseColumn("content")]

    # Python field: publication_time, maps to 'published_at' column
    publication_time: Annotated[Optional[datetime], UseColumn("published_at")] = None

    # Python field: is_published, Database column: published
    is_published: Annotated[bool, UseColumn("published")]


class MappedComment(DefaultTimestampMixin, ActiveRecord):
    __primary_key__ = "id"
    """Comment model with custom column name mappings for testing in basic feature."""

    @classmethod
    def table_name(cls):
        return "comments"

    # Python field: comment_id, Database column: id
    comment_id: Annotated[Optional[int], UseSqlType(IntegerType()), UseColumn("id")] = None

    # Python field: post_id, Database column: post_ref
    post_id: Annotated[int, UseColumn("post_ref")]

    # Python field: author_id: Annotated[int, UseColumn("author")]
    author_id: Annotated[int, UseColumn("author")]

    # Python field: comment_text, Database column: text
    comment_text: Annotated[str, UseColumn("text")]

    # Python field: comment_creation_date, maps to 'created_at' column.
    # This overrides the `created_at` field from DefaultTimestampMixin.
    comment_creation_date: Annotated[Optional[datetime], UseColumn("created_at")] = None

    # Python field: is_approved, Database column: approved
    is_approved: Annotated[bool, UseColumn("approved")]


class AsyncMappedComment(DefaultTimestampMixin, AsyncActiveRecord):
    __primary_key__ = "id"
    """Comment model with custom column name mappings for testing in basic feature."""

    @classmethod
    def table_name(cls):
        return "comments"

    c: ClassVar[FieldProxy] = FieldProxy()

    # Python field: comment_id, Database column: id
    comment_id: Annotated[Optional[int], UseSqlType(IntegerType()), UseColumn("id")] = None

    # Python field: post_id, Database column: post_ref
    post_id: Annotated[int, UseColumn("post_ref")]

    # Python field: author_id: Annotated[int, UseColumn("author")]
    author_id: Annotated[int, UseColumn("author")]

    # Python field: comment_text, Database column: text
    comment_text: Annotated[str, UseColumn("text")]

    # Python field: comment_creation_date, maps to 'created_at' column.
    # This overrides the `created_at` field from DefaultTimestampMixin.
    comment_creation_date: Annotated[Optional[datetime], UseColumn("created_at")] = None

    # Python field: is_approved, Database column: approved
    is_approved: Annotated[bool, UseColumn("approved")]


class IntToStringAdapter(BaseSQLTypeAdapter):
    """A simple type adapter that converts an integer for the DB to a string for Python."""

    def __init__(self):
        super().__init__()
        self.register_type(str, int)  # Python 'str' can be converted to DB 'int'

    def _do_to_database(
        self, value: Any, target_type: Type, options: Optional[Dict[str, Any]] = None
    ) -> Any:
        # The 'notes' attribute on the model is a str, which we convert to an int for the DB.
        return int(value)

    def _do_from_database(
        self, value: Any, target_type: Type, options: Optional[Dict[str, Any]] = None
    ) -> Any:
        # The 'remarks' column in the DB is an int, which we convert to a str for the model attribute.
        return str(value)


class ColumnMappingModel(ActiveRecord):
    __primary_key__ = "id"
    """
    A model demonstrating various valid uses of UseColumn and UseAdapter,
    including mapping the primary key attribute.
    """

    @classmethod
    def table_name(cls):
        return "column_mapping_items"

    # Primary key defaults to 'id'. item_id attribute maps to this 'id' column.
    item_id: Annotated[Optional[int], UseSqlType(IntegerType()), UseColumn("id")] = Field(
        default=None
    )
    name: str  # Default mapping
    item_count: Annotated[int, UseColumn("item_total")]  # Mapped to 'item_total'
    notes: Annotated[
        str, UseAdapter(IntToStringAdapter(), target_db_type=int), UseColumn("remarks")
    ]  # Mapped to 'remarks' with an adapter


class AsyncColumnMappingModel(AsyncActiveRecord):
    __primary_key__ = "id"
    """
    A model demonstrating various valid uses of UseColumn and UseAdapter,
    including mapping the primary key attribute.
    """

    @classmethod
    def table_name(cls):
        return "column_mapping_items"

    c: ClassVar[FieldProxy] = FieldProxy()

    # Primary key defaults to 'id'. item_id attribute maps to this 'id' column.
    item_id: Annotated[Optional[int], UseSqlType(IntegerType()), UseColumn("id")] = Field(
        default=None
    )
    name: str  # Default mapping
    item_count: Annotated[int, UseColumn("item_total")]  # Mapped to 'item_total'
    notes: Annotated[
        str, UseAdapter(IntToStringAdapter(), target_db_type=int), UseColumn("remarks")
    ]  # Mapped to 'remarks' with an adapter


class ListToStringAdapter(BaseSQLTypeAdapter):
    """Converts a Python list of strings to a single comma-separated string for the DB."""

    def __init__(self):
        super().__init__()
        self.register_type(list, str)

    def _do_to_database(
        self, value: List[str], target_type: Type, options: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        if value is None:
            return None
        # Join the list elements with commas
        return ",".join(value)

    def _do_from_database(
        self, value: str, target_type: Type, options: Optional[Dict[str, Any]] = None
    ) -> Optional[List[str]]:
        if value is None:
            return None

        # Handle different string representations of lists
        if isinstance(value, str):
            # Check if it looks like a Python list representation (with brackets)
            if value.startswith("[") and value.endswith("]"):
                # It's a string representation of a list, try to parse it
                import ast

                try:
                    parsed_value = ast.literal_eval(value)
                    if isinstance(parsed_value, list):
                        return parsed_value
                    else:
                        # If it's not a list after parsing, return as single-item list
                        return [parsed_value] if parsed_value is not None else []
                except (ValueError, SyntaxError):
                    # If parsing fails, fall back to comma splitting
                    pass

            # Also handle if it looks like a Python list representation but with quotes around the whole thing
            # For example: "['tag1', 'tag2']" might become "'['tag1', 'tag2']'" after some processing
            # So we try to strip outer quotes first
            stripped_value = value.strip().strip("\"'")
            if stripped_value.startswith("[") and stripped_value.endswith("]"):
                import ast

                try:
                    parsed_value = ast.literal_eval(stripped_value)
                    if isinstance(parsed_value, list):
                        return parsed_value
                except (ValueError, SyntaxError):
                    pass

            # If not a list representation or parsing failed, split by comma
            if value:
                return [item.strip().strip("\"'") for item in value.split(",")]
            else:
                return []

        # A backend with a native array column returns a list/tuple as-is.
        if isinstance(value, (list, tuple)):
            return list(value)
        # If value is not a string, return as is (though this shouldn't happen with proper DB integration)
        return [value] if value is not None else []


# New adapter for JSON string conversion


class JsonToStringAdapter(BaseSQLTypeAdapter):
    """Converts a Python dictionary to a JSON string for the DB."""

    def __init__(self):
        super().__init__()
        self.register_type(dict, str)

    def _do_to_database(
        self, value: Dict, target_type: Type, options: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        if value is None:
            return None
        return json.dumps(value)

    def _do_from_database(
        self, value: str, target_type: Type, options: Optional[Dict[str, Any]] = None
    ) -> Optional[Dict]:
        if value is None:
            return None
        return json.loads(value)


class MixedAnnotationModel(ActiveRecord):
    __primary_key__ = "id"
    """A model with various combinations of annotations to test field mapping and adapters."""

    @classmethod
    def table_name(cls):
        return "mixed_annotation_items"

    # 1. Standard Python type
    name: str

    # 2. Field with a different column name
    item_id: Annotated[int, UseSqlType(IntegerType()), UseColumn("id")]

    # 3. Field using a type adapter
    tags: Annotated[List[str], UseAdapter(ListToStringAdapter(), str), UseSqlType(TextType())]

    # 4. Field with both a different column name and a type adapter
    #    Now uses the correct JsonToStringAdapter for dictionary serialization
    metadata: Annotated[
        Optional[Dict],
        UseColumn("meta"),
        UseAdapter(JsonToStringAdapter(), str),
        UseSqlType(TextType()),
    ] = None

    # 5. Field that is nullable
    description: Optional[str] = None

    # 6. Field with a default value
    status: Annotated[str, UseSqlType(VarCharType(length=32))] = "active"


class AsyncMixedAnnotationModel(AsyncActiveRecord):
    __primary_key__ = "id"
    """A model with various combinations of annotations to test field mapping and adapters."""

    @classmethod
    def table_name(cls):
        return "mixed_annotation_items"

    c: ClassVar[FieldProxy] = FieldProxy()

    # 1. Standard Python type
    name: str

    # 2. Field with a different column name
    item_id: Annotated[int, UseSqlType(IntegerType()), UseColumn("id")]

    # 3. Field using a type adapter
    tags: Annotated[List[str], UseAdapter(ListToStringAdapter(), str), UseSqlType(TextType())]

    # 4. Field with both a different column name and a type adapter
    #    Now uses the correct JsonToStringAdapter for dictionary serialization
    metadata: Annotated[
        Optional[Dict],
        UseColumn("meta"),
        UseAdapter(JsonToStringAdapter(), str),
        UseSqlType(TextType()),
    ] = None

    # 5. Field that is nullable
    description: Optional[str] = None

    # 6. Field with a default value
    status: Annotated[str, UseSqlType(VarCharType(length=32))] = "active"


class BulkUser(IntegerPKMixin, ActiveRecord):
    @classmethod
    def table_name(cls):
        return "bulk_users"

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    name: str
    age: int = 0
    email: Optional[str] = None


class AsyncBulkUser(IntegerPKMixin, AsyncActiveRecord):
    @classmethod
    def table_name(cls):
        return "bulk_users"

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    name: str
    age: int = 0
    email: Optional[str] = None


def _generated_doubled(dialect):
    """A stored generated column expression: ``doubled = base * 2``."""
    return ColumnGeneratedConstraint(
        dialect,
        BinaryExpression(
            dialect,
            "*",
            Column(dialect, "base"),
            Parameter(dialect, 2, inline=True),
        ),
        storage_type=GeneratedColumnType.STORED,
    )


class GeneratedSnapshotUser(IntegerPKMixin, ActiveRecord):
    """A row with a stored generated column for the delete-snapshot contract."""

    @classmethod
    def table_name(cls):
        return "snapshot_generated_users"

    __table_generated_columns__ = ("doubled",)

    c: ClassVar[FieldProxy] = FieldProxy()

    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    base: Annotated[int, UseSqlType(IntegerType())]
    doubled: Annotated[
        int,
        UseSqlType(IntegerType()),
        UseGeneratedColumn(_generated_doubled),
    ] = 0


class UserDdl(IntegerPKMixin, ActiveRecord):
    """DDL source for ``users``: the columns the mapped projections write.

    Every data column is nullable because the projection models insert subsets
    of them; the fixture states that nullability explicitly, since a model
    declaration alone no longer produces table DDL.
    """

    @classmethod
    def table_name(cls):
        return "users"

    id: Annotated[Optional[int], UseSqlType(IntegerType())] = None
    username: Annotated[str, SQL_NULLABLE]
    email: Annotated[str, SQL_NULLABLE]
    age: Optional[int] = None
    balance: Annotated[float, SQL_NULLABLE] = 0.0
    is_active: Annotated[bool, SQL_NULLABLE] = True
    created_at: Annotated[
        Optional[datetime], UseSqlType(TimestampType(precision=3)), SQL_NULLABLE
    ] = None
    updated_at: Annotated[
        Optional[datetime], UseSqlType(TimestampType(precision=3)), SQL_NULLABLE
    ] = None


_OPS = (Operation("create_table"), Operation("insert"), Operation("drop_table"))

#: Bounded length for comparable text (a VARCHAR that fits every index limit
#: the suite meets, including MySQL's 191-character utf8mb4 budget).
_SHORT_TEXT_LENGTH = 191


def users_columns(dialect):
    """The ``users`` columns: every data column nullable for its projections."""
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
        ColumnDefinition(
            dialect, "username", VarCharType(dialect, _SHORT_TEXT_LENGTH), constraints=nullable(dialect)
        ),
        ColumnDefinition(
            dialect, "email", VarCharType(dialect, _SHORT_TEXT_LENGTH), constraints=nullable(dialect)
        ),
        ColumnDefinition(dialect, "age", IntegerType(dialect)),
        ColumnDefinition(dialect, "balance", DoubleType(dialect), constraints=nullable(dialect)),
        ColumnDefinition(dialect, "is_active", BooleanType(dialect), constraints=nullable(dialect)),
        ColumnDefinition(
            dialect,
            "created_at",
            TimestampType(dialect, precision=3),
            constraints=nullable(dialect),
        ),
        ColumnDefinition(
            dialect,
            "updated_at",
            TimestampType(dialect, precision=3),
            constraints=nullable(dialect),
        ),
    ]


def validated_field_users_columns(dialect):
    """The ``validated_field_users`` columns: the custom-validator model."""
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
        ColumnDefinition(
            dialect, "username", VarCharType(dialect, _SHORT_TEXT_LENGTH), constraints=required(dialect)
        ),
        ColumnDefinition(
            dialect, "email", VarCharType(dialect, _SHORT_TEXT_LENGTH), constraints=required(dialect)
        ),
        ColumnDefinition(dialect, "age", IntegerType(dialect)),
        ColumnDefinition(dialect, "balance", DoubleType(dialect)),
        ColumnDefinition(dialect, "credit_score", IntegerType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "status", TextType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "is_active", BooleanType(dialect)),
    ]


def bulk_users_columns(dialect):
    """The ``bulk_users`` columns used by the batch-insert tests."""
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
        ColumnDefinition(
            dialect, "name", VarCharType(dialect, _SHORT_TEXT_LENGTH), constraints=required(dialect)
        ),
        ColumnDefinition(dialect, "age", IntegerType(dialect), constraints=required(dialect)),
        ColumnDefinition(dialect, "email", VarCharType(dialect, _SHORT_TEXT_LENGTH)),
    ]


def validated_users_columns(dialect):
    """The ``validated_users`` columns: username/email are required."""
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
        ColumnDefinition(
            dialect, "username", VarCharType(dialect, _SHORT_TEXT_LENGTH), constraints=required(dialect)
        ),
        ColumnDefinition(
            dialect, "email", VarCharType(dialect, _SHORT_TEXT_LENGTH), constraints=required(dialect)
        ),
        ColumnDefinition(dialect, "age", IntegerType(dialect)),
    ]


def snapshot_generated_users_columns(dialect):
    """The ``snapshot_generated_users`` columns: one stored generated column."""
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
        ColumnDefinition(dialect, "base", IntegerType(dialect), constraints=required(dialect)),
        ColumnDefinition(
            dialect,
            "doubled",
            IntegerType(dialect),
            constraints=required(dialect),
            generated_expression=_generated_doubled(dialect),
        ),
    ]


#: The generated-column table is created inside its one test (only some
#: dialects can build it), so it is not part of any directory's table set.
GENERATED_SNAPSHOT_FIXTURE = TableFixture(
    table="snapshot_generated_users",
    source=GeneratedSnapshotUser,
    columns=snapshot_generated_users_columns,
)


BASIC_TABLES = (User, BulkUser, ValidatedUser)
USER_FIXTURES = (
    TableFixture(
        table="users", source=UserDdl, operations=_OPS, columns=users_columns
    ),
)
VALIDATED_FIELD_FIXTURES = (
    TableFixture(
        table="validated_field_users",
        source=ValidatedFieldUser,
        operations=_OPS,
        columns=validated_field_users_columns,
    ),
)
BULK_FIXTURES = (
    TableFixture(
        table="bulk_users", source=BulkUser, operations=_OPS, columns=bulk_users_columns
    ),
)
BASIC_FIXTURES = (
    USER_FIXTURES
    + BULK_FIXTURES
    + (
        TableFixture(
            table="validated_users",
            source=ValidatedUser,
            operations=_OPS,
            columns=validated_users_columns,
        ),
    )
)
