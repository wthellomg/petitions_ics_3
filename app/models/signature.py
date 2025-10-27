# Signature model for the petitions system
# Represents individual signatures on petitions
from datetime import datetime
from sqlalchemy import Integer, DateTime, String, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

class Signature(Base):
    """Signature model representing user signatures on petitions"""
    __tablename__ = "signatures"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    petition_id: Mapped[int] = mapped_column(ForeignKey("petitions.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    signer_name: Mapped[str] = mapped_column(String(255))  # Name of the person signing
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    petition: Mapped["Petition"] = relationship(back_populates="signatures")
    user: Mapped["User"] = relationship(back_populates="signatures")
