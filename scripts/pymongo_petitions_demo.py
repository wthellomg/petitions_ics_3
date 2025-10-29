# scripts/pymongo_petitions_demo.py
# Safe: uses separate demo collections; does not touch app collections.
# Demonstrates: connect, insert_one/insert_many, find, projection, sort, update_one, delete_one, countDocuments.
from pymongo import MongoClient
from datetime import datetime, UTC

MONGO_URI = "mongodb://127.0.0.1:27017"
DB_NAME = "petitions_mongo_demo"
COL_P = "demo_petitions"
COL_S = "demo_signatures"


def main(keep=False):
    cli = MongoClient(MONGO_URI)
    db = cli[DB_NAME]
    p = db[COL_P]
    s = db[COL_S]

    # cleanup if left from previous runs
    p.drop()
    s.drop()

    # create some data
    r1 = p.insert_one({"title": "Improve bicycle lanes", "description": "Add protected lanes.", "status": "open",
                       "created_at": datetime.now(UTC)})
    pid1 = r1.inserted_id
    p.insert_many([
        {"title": "Plant 1000 trees", "description": "Urban greening.", "status": "open",
         "created_at": datetime.now(UTC)},
        {"title": "Noise control near airport", "description": "Reduce night flights.", "status": "open",
         "created_at": datetime.now(UTC)},
    ])

    s1 = s.insert_one({"petition_id": pid1, "signer_name": "Alice Doe", "created_at": datetime.now(UTC)}).inserted_id
    s.insert_many([
        {"petition_id": pid1, "signer_name": "Bob Smith", "created_at": datetime.now(UTC)},
        {"petition_id": pid1, "signer_name": "Charlie Ray", "created_at": datetime.now(UTC)},
        {"petition_id": pid1, "signer_name": "Dana Lee", "created_at": datetime.now(UTC)},
    ])

    # queries
    all_petitions = list(p.find({}, {"title": 1, "status": 1}).sort("_id", 1))
    print("All petitions (projection):", all_petitions)

    # simple "join" via two queries: count signatures for first two petitions
    first_two = list(p.find({}, {"title": 1}).sort("_id", 1).limit(2))
    for doc in first_two:
        cnt = s.count_documents({"petition_id": doc["_id"]})
        print(f"{doc['_id']} {doc['title']} -> signatures: {cnt}")

    one_by_title = p.find_one({"title": "Improve bicycle lanes"}, {"_id": 1, "status": 1})
    print("Single by title:", one_by_title)

    # update and delete
    p.update_one({"_id": pid1}, {"$set": {"status": "closed"}})
    s.delete_one({"_id": s1})

    if keep:
        print("Keep mode: collections preserved.")
    else:
        s.drop()
        p.drop()
        print("Cleanup: demo collections dropped.")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Petitions-themed pymongo demo")
    ap.add_argument("--keep", action="store_true", help="Keep demo collections after run")
    args = ap.parse_args()
    main(keep=args.keep)
