# User model for the petitions system
# Defines user accounts with authentication and authorization
from datetime import datetime
from enum import Enum
from sqlalchemy import String, Integer, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

class UserRole(str, Enum):
    """User roles for authorization"""
    admin = "admin"  # Full system access
    user = "user"    # Standard user access

class User(Base):
    """User model representing platform users"""
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default=UserRole.user.value)
    password_hash: Mapped[str] = mapped_column(String(255))  # Hashed password for security
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    petitions: Mapped[list["Petition"]] = relationship(back_populates="author", cascade="all, delete-orphan")
    signatures: Mapped[list["Signature"]] = relationship(back_populates="user", cascade="all, delete-orphan")
