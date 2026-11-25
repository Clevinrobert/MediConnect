"""
Read-Only Auxiliary Table Mappings for External Cross-Service Dependencies.
Preserves foreign key navigation and join relationships in the shared MySQL database
WITHOUT claiming ownership or modifying external services.

Tables owned externally:
- users (owned by Identity Service, Port 8001)
"""

from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Boolean,
)
from app.db.session import Base

# Cross-engine primary key compatibility (SQLite requires Integer for autoincrement)
PK_BIGINT = BigInteger().with_variant(Integer, "sqlite")


class User(Base):
    """Read-only view of users table (owned by Identity Service)."""
    __tablename__ = "users"

    id = Column(PK_BIGINT, primary_key=True, autoincrement=True)
    username = Column(String(150), unique=True, nullable=False, index=True)
    email = Column(String(254), unique=True, nullable=False, index=True)
    phone_number = Column(String(32), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

