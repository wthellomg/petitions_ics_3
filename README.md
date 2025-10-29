# Petitions ICS 3 – MongoDB edition

This project continues development of the web application started in Lab 1 (Petitions ICS) and extended in Lab 2.  
The primary goal of this edition is to migrate the backend database to **MongoDB** and demonstrate MongoDB-specific
capabilities using the `pymongo` library.

## Main differences from previous versions

- Switched from SQL relational storage to **MongoDB** (document-oriented model)
- Full data migration from the previous SQLite database (`old_data.db`) to MongoDB
- Added **full-text search** across petition titles and descriptions (MongoDB text index)
- Added **pagination** using cursors: `find().skip().limit()`
- Introduced direct MongoDB access using **pymongo** (no ORM for new features)
- Preserved all existing core features:
    - user authentication and admin privileges
    - creating and editing petitions
    - signing with per-user signature restriction
    - statistics and popularity listings

## Additional scripts included

- `scripts/migrate_sqlite_to_mongo.py`  
  Migrates users, petitions and signatures from SQLite into MongoDB with id consistency
- `scripts/pymongo_petitions_demo.py`  
  CRUD demonstration on demo collections using plain pymongo
- `scripts/seed_mongo_petitions.py`  
  Optional data generator for pagination and search testing

---

This version keeps the original purpose of the project while demonstrating the advantages of a schemaless database,
indexed text search, flexible queries and efficient cursor-based data retrieval in MongoDB.
