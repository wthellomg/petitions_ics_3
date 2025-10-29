# app/db/mongo.py
from pymongo import MongoClient
from typing import Generator

MONGO_URI = "mongodb://127.0.0.1:27017"
MONGO_DB = "petitions_mongo"

_client = None


def get_mongo_client() -> MongoClient:
    """Get MongoDB client singleton"""
    global _client
    if _client is None:
        _client = MongoClient(MONGO_URI)
    return _client


def get_mongo_db():
    """Get MongoDB database"""
    client = get_mongo_client()
    return client[MONGO_DB]


def get_db():
    """FastAPI dependency for MongoDB database"""
    db = get_mongo_db()
    try:
        yield db
    finally:
        pass  # MongoDB handles connection pooling automatically
