# Application configuration using Pydantic Settings
# This module handles environment-based configuration for the petitions application
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    """Application settings loaded from environment variables or defaults"""
    app_name: str = "Petitions ICS"
    debug: bool = True  # Enable debug mode for development
    database_url: str = "sqlite:///./petitions.db"  # SQLite database for simplicity
    secret_key: str = "secretekey"  # Secret key for session signing

    class Config:
        env_file = ".env"  # Load settings from .env file if present

# Global settings instance
settings = Settings()
