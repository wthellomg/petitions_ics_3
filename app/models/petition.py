# Petition model for the petitions system
# Represents individual petitions that users can create and sign
from datetime import datetime
from enum import Enum
from sqlalchemy import String, Integer, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

class PetitionStatus(str, Enum):
    """Petition status lifecycle"""
    open = "open"     # Accepting signatures
    closed = "closed" # No longer accepting signatures

class Petition(Base):
    """Petition model representing user-created petitions"""
    __tablename__ = "petitions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str] = mapped_column(String(4000))
    status: Mapped[str] = mapped_column(String(16), default=PetitionStatus.open.value)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    author: Mapped["User"] = relationship(back_populates="petitions")
    signatures: Mapped[list["Signature"]] = relationship(back_populates="petition", cascade="all, delete-orphan")
