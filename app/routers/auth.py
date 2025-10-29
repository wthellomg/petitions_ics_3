from typing import Annotated
from fastapi import APIRouter, Request, Depends, Form, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pymongo.database import Database

from app.db.mongo import get_db
from app.core.security import hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])
templates = Jinja2Templates(directory="app/templates")

DbDep = Annotated[Database, Depends(get_db)]


def set_session(resp: RedirectResponse, user: dict):
    resp.set_cookie(key="session", value="1", httponly=True)


@router.get("/register", response_class=HTMLResponse)
def register_form(request: Request):
    return templates.TemplateResponse("auth/register.html", {"request": request})


@router.post("/register")
def register(
        request: Request,
        db: DbDep,
        email: str = Form(...),
        full_name: str = Form(...),
        password: str = Form(...),
):
    users_col = db["users"]

    existing = users_col.find_one({"email": email})
    if existing:
        raise HTTPException(status_code=400, detail="Email is already registered")

    total_users = users_col.count_documents({})
    role = "admin" if total_users == 0 else "user"

    # Get next ID (simple auto-increment simulation)
    max_id_doc = users_col.find_one(sort=[("_id", -1)])
    next_id = (max_id_doc["_id"] + 1) if max_id_doc else 1

    user = {
        "_id": next_id,
        "email": email,
        "full_name": full_name,
        "role": role,
        "password_hash": hash_password(password),
    }
    users_col.insert_one(user)

    request.session["user_id"] = user["_id"]
    request.session["email"] = user["email"]
    request.session["role"] = user["role"]

    resp = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    set_session(resp, user)
    return resp


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request):
    return templates.TemplateResponse("auth/login.html", {"request": request})


@router.post("/login")
def login(
        request: Request,
        db: DbDep,
        email: str = Form(...),
        password: str = Form(...),
):
    users_col = db["users"]
    user = users_col.find_one({"email": email})

    if not user or not verify_password(password, user["password_hash"]):
        raise HTTPException(status_code=400, detail="Invalid credentials")

    request.session["user_id"] = user["_id"]
    request.session["email"] = user["email"]
    request.session["role"] = user["role"]

    resp = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    set_session(resp, user)
    return resp


@router.get("/logout")
def logout(request: Request):
    request.session.clear()
    resp = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    resp.delete_cookie("session")
    return resp
