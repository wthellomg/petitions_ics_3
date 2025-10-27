# Pydantic schemas for API request/response validation
# These schemas define the structure of data for the REST API endpoints
from pydantic import BaseModel, Field

class PetitionOut(BaseModel):
    """Schema for petition data in API responses"""
    id: int
    title: str
    description: str
    status: str
    author_id: int

    class Config:
        from_attributes = True  # Enable ORM model to schema conversion

class PetitionCreate(BaseModel):
    """Schema for creating new petitions via API"""
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=3, max_length=4000)

class PetitionUpdate(BaseModel):
    """Schema for updating existing petitions via API"""
    title: str | None = Field(default=None, min_length=3, max_length=255)
    description: str | None = Field(default=None, min_length=3, max_length=4000)
    status: str | None = None

class SignatureOut(BaseModel):
    """Schema for signature data in API responses"""
    id: int
    petition_id: int
    user_id: int | None
    signer_name: str

    class Config:
        from_attributes = True  # Enable ORM model to schema conversion
