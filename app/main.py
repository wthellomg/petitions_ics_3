# FastAPI application for Petitions Information System
# This is a server-rendered web application with REST API capabilities
from fastapi import FastAPI, Request, Depends
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.core.config import settings
from app.db.session import engine, get_db
from app.db.base import Base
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
    """Initialize database tables on application startup"""
    Base.metadata.create_all(bind=engine)


@app.get("/", response_class=HTMLResponse)
async def home(request: Request, db: Session = Depends(get_db)):
    """Home page displaying platform statistics and recent activity"""
    from app.models.user import User
    from app.models.petition import Petition
    from app.models.signature import Signature

    # Get platform statistics
    users_count = db.query(func.count(User.id)).scalar() or 0
    petitions_count = db.query(func.count(Petition.id)).scalar() or 0
    signatures_count = db.query(func.count(Signature.id)).scalar() or 0

    # Get recent petitions (latest 5)
    recent = (
        db.query(Petition)
        .order_by(Petition.id.desc())
        .limit(5)
        .all()
    )

    # Get top petitions by signature count
    top = (
        db.query(Petition, func.count(Signature.id).label("sig_count"))
        .outerjoin(Signature, Signature.petition_id == Petition.id)
        .group_by(Petition.id)
        .order_by(func.count(Signature.id).desc())
        .limit(5)
        .all()
    )

    ctx = {
        "request": request,
        "stats": {
            "users": users_count,
            "petitions": petitions_count,
            "signatures": signatures_count,
        },
        "recent": recent,
        "top": top,
    }
    return templates.TemplateResponse("home.html", ctx)


# Include application routers
app.include_router(auth.router)
app.include_router(petitions.router)
