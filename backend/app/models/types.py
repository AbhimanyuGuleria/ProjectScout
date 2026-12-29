"""Small helpers for consistent SQLAlchemy model definitions."""

from enum import StrEnum

from sqlalchemy import Enum as SAEnum


def enum_type(enum_cls: type[StrEnum], name: str, *, length: int = 32) -> SAEnum:
    """Build a VARCHAR-backed enum with a database check constraint.

    Native PostgreSQL enums complicate reversible migrations, so enums are
    stored as constrained strings while remaining typed Python ``StrEnum``
    values in the ORM and API.
    """
    return SAEnum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
        length=length,
    )
