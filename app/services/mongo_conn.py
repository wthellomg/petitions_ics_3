from pymongo import MongoClient
from functools import lru_cache
import os

MONGO_URI = os.getenv("MONGO_URI", "mongodb://127.0.0.1:27017")
MONGO_DB = os.getenv("MONGO_DB", "petitions_mongo")


@lru_cache(maxsize=1)
def get_db():
    cli = MongoClient(MONGO_URI)
    return cli[MONGO_DB]
