# FastAPI application for Petitions Information System
# This is a server-rendered web application with REST API capabilities
from fastapi import FastAPI, Request, Depends
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from pymongo.errors import OperationFailure
from starlette.middleware.sessions import SessionMiddleware
from pymongo.database import Database
from pymongo import ASCENDING
from app.core.config import settings
from app.db.mongo import get_db, get_mongo_client
from app.routers import petitions
from app.routers import auth

# Initialize FastAPI application with API documentation
app = FastAPI(
    title=f"{settings.app_name} API",
    version="0.1.0",
    description="Server-rendered HTML + REST API for petitions domain.",
    docs_url="/api-docs",
    redoc_url="/api-redoc",
    openapi_url="/api-openapi.json",
)

# Add session middleware for user authentication
app.add_middleware(SessionMiddleware, secret_key=settings.secret_key)

# Configure Jinja2 templates and static files
templates = Jinja2Templates(directory="app/templates")
app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.on_event("startup")
def on_startup():
    client = get_mongo_client()
    db = client["petitions_mongo"]

    def safe_index(collection, keys, name=None, unique=False, **kwargs):
        try:
            db[collection].create_index(keys, name=name, unique=unique, **kwargs)
        except OperationFailure as e:
            if e.code != 85:
                raise

    safe_index("users", [("email", ASCENDING)], name="email_unique", unique=True)
    safe_index("petitions", [("author_id", ASCENDING)], name="petitions_author_id")
    safe_index("petitions", [("status", ASCENDING)], name="petitions_status")
    safe_index("signatures", [("petition_id", ASCENDING)], name="sig_petition_id")
    safe_index("signatures", [("user_id", ASCENDING)], name="sig_user_id")

    safe_index(
        "signatures",
        [("petition_id", ASCENDING), ("user_id", ASCENDING)],
        name="uix_petition_user",
        unique=True,
        partialFilterExpression={"user_id": {"$type": "number"}},
    )

    print("MongoDB indexes ensured successfully")


@app.get("/", response_class=HTMLResponse)
async def home(request: Request, db: Database = Depends(get_db)):
    """Home page displaying platform statistics and recent activity"""
    users_col = db["users"]
    petitions_col = db["petitions"]
    signatures_col = db["signatures"]

    # Get platform statistics
    users_count = users_col.count_documents({})
    petitions_count = petitions_col.count_documents({})
    signatures_count = signatures_col.count_documents({})

    # Get recent petitions (latest 5)
    recent = list(
        petitions_col.find().sort("_id", -1).limit(5)
    )

    # Get top petitions by signature count using aggregation pipeline
    top = list(
        petitions_col.aggregate([
            {
                "$lookup": {
                    "from": "signatures",
                    "localField": "_id",
                    "foreignField": "petition_id",
                    "as": "sigs"
                }
            },
            {
                "$addFields": {
                    "sig_count": {"$size": "$sigs"}
                }
            },
            {
                "$sort": {"sig_count": -1}
            },
            {
                "$limit": 5
            },
            {
                "$project": {
                    "sigs": 0  # Remove the sigs array from output
                }
            }
        ])
    )

    # Convert aggregation result to match template expectations
    top_formatted = [(item, item["sig_count"]) for item in top]

    ctx = {
        "request": request,
        "stats": {
            "users": users_count,
            "petitions": petitions_count,
            "signatures": signatures_count,
        },
        "recent": recent,
        "top": top_formatted,
    }
    return templates.TemplateResponse("home.html", ctx)


# Include application routers
app.include_router(auth.router)
app.include_router(petitions.router)
