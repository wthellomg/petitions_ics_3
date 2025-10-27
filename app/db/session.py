# Database session management for SQLAlchemy
# Handles database engine creation and session dependency injection
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import settings

# SQLite-specific connection arguments to allow multi-threaded access
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

# Create database engine with appropriate settings
engine = create_engine(settings.database_url, echo=False, connect_args=connect_args)

# Session factory for creating database sessions
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

def get_db():
    """FastAPI dependency for database session management"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
