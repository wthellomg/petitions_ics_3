# Password hashing and verification utilities
# Uses bcrypt with SHA-256 preprocessing to handle long passwords securely
from passlib.context import CryptContext

# Configure password hashing context
# bcrypt_sha256 removes the 72-byte password limit by hashing with SHA-256 first
pwd_context = CryptContext(schemes=["bcrypt_sha256"], deprecated="auto")

def hash_password(plain: str) -> str:
    """Hash a plain text password for secure storage"""
    return pwd_context.hash(plain)

def verify_password(plain: str, hashed: str) -> bool:
    """Verify a plain text password against its hash"""
    return pwd_context.verify(plain, hashed)
