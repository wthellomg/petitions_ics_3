# scripts/migrate_sqlite_to_mongo.py
from __future__ import annotations
from pathlib import Path
import sys
from datetime import datetime
from typing import Optional

from sqlalchemy import create_engine, MetaData, select
from sqlalchemy.orm import Session

from pymongo import MongoClient, ASCENDING
from pymongo.errors import DuplicateKeyError

# Make project importable if needed (run from project root)
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

SQLITE_URL = "sqlite:///./old_data.db"  # your file renamed and placed in project root
MONGO_URI = "mongodb://127.0.0.1:27017"
MONGO_DB = "petitions_mongo"


def normalize_status(value: Optional[str]) -> str:
    if not value:
        return "open"
    if value == "draft":
        return "open"
    if value in ("open", "closed"):
        return value
    return "open"


def to_dt(v):
    # SQLite returns str/datetime/None; keep as-is or coerce to datetime if needed
    return v


def main():
    # 0) sanity check for the source file
    from pathlib import Path
    if not Path("old_data.db").exists():
        raise SystemExit("old_data.db not found in project root. Put your SQLite dump there or adjust SQLITE_URL.")

    # 1) reflect SQLite
    src_engine = create_engine(SQLITE_URL)
    src_meta = MetaData()
    src_meta.reflect(bind=src_engine)

    # 2) fetch tables by name (no boolean casting)
    t_users = src_meta.tables.get("users")
    t_petitions = src_meta.tables.get("petitions")
    t_signatures = src_meta.tables.get("signatures")

    # 3) explicit None-check
    missing = [name for name, tbl in [
        ("users", t_users),
        ("petitions", t_petitions),
        ("signatures", t_signatures),
    ] if tbl is None]

    if missing:
        available = ", ".join(sorted(src_meta.tables.keys())) or "(no tables)"
        raise SystemExit(
            f"Required tables missing: {missing}. "
            f"Available in old_data.db: {available}. "
            f"If your schema uses different names, adjust the script accordingly."
        )

    # 2) Connect Mongo
    mcli = MongoClient(MONGO_URI)
    db = mcli[MONGO_DB]
    c_users = db["users"]
    c_petitions = db["petitions"]
    c_signatures = db["signatures"]

    # Create helpful indexes
    c_users.create_index([("email", ASCENDING)], name="email_unique", unique=True)
    c_petitions.create_index([("author_id", ASCENDING)], name="petitions_author_id")
    c_signatures.create_index([("petition_id", ASCENDING)], name="sig_petition_id")
    c_signatures.create_index([("user_id", ASCENDING)], name="sig_user_id")
    c_signatures.create_index(
        [("petition_id", ASCENDING), ("user_id", ASCENDING)],
        name="uix_petition_user",
        unique=True,
        partialFilterExpression={"user_id": {"$type": "number"}}  # allow null user_id duplicates
    )

    # 3) Read and insert
    with src_engine.connect() as conn:
        # users
        users_rows = conn.execute(select(t_users)).mappings().all()
        # petitions
        petitions_rows = conn.execute(select(t_petitions)).mappings().all()
        # signatures
        signatures_rows = conn.execute(select(t_signatures)).mappings().all()

    # 3.1 users
    for r in users_rows:
        doc = {
            "_id": int(r["id"]),
            "email": r["email"],
            "full_name": r.get("full_name") or "",
            "role": r.get("role") or "user",
            "password_hash": r.get("password_hash") or "",
            "created_at": to_dt(r.get("created_at")),
        }
        try:
            c_users.insert_one(doc)
        except DuplicateKeyError:
            # If re-run, replace existing
            c_users.replace_one({"_id": doc["_id"]}, doc, upsert=True)

    # 3.2 petitions
    for r in petitions_rows:
        doc = {
            "_id": int(r["id"]),
            "title": r["title"],
            "description": r.get("description") or "",
            "status": normalize_status(r.get("status")),
            "author_id": int(r["author_id"]),
            "created_at": to_dt(r.get("created_at")),
        }
        try:
            c_petitions.insert_one(doc)
        except DuplicateKeyError:
            c_petitions.replace_one({"_id": doc["_id"]}, doc, upsert=True)

    # 3.3 signatures
    skipped = 0
    for r in signatures_rows:
        pid = int(r["petition_id"])
        uid = int(r["user_id"]) if r.get("user_id") is not None else None
        doc = {
            "_id": int(r["id"]),
            "petition_id": pid,
            "user_id": uid,
            "signer_name": r.get("signer_name") or "",
            "created_at": to_dt(r.get("created_at")),
        }
        # Skip orphans: require petition, and if user_id present then require user too
        if not c_petitions.count_documents({"_id": pid}, limit=1):
            skipped += 1
            continue
        if uid is not None and not c_users.count_documents({"_id": uid}, limit=1):
            skipped += 1
            continue
        try:
            c_signatures.insert_one(doc)
        except DuplicateKeyError:
            c_signatures.replace_one({"_id": doc["_id"]}, doc, upsert=True)

    print(f"Migrated users: {len(users_rows)}")
    print(f"Migrated petitions: {len(petitions_rows)}")
    print(f"Migrated signatures: {len(signatures_rows) - skipped} (skipped {skipped} orphans)")


if __name__ == "__main__":
    main()
