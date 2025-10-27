from typing import Annotated
from fastapi import APIRouter, Request, Depends, Form, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.db.session import get_db
from app.models.user import User, UserRole
from app.core.security import hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])
templates = Jinja2Templates(directory="app/templates")

DbDep = Annotated[Session, Depends(get_db)]

def set_session(resp: RedirectResponse, user: User):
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
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email is already registered")

    total_users = db.query(func.count(User.id)).scalar() or 0
    role = UserRole.admin.value if total_users == 0 else UserRole.user.value

    user = User(
        email=email,
        full_name=full_name,
        role=role,
        password_hash=hash_password(password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    request.session["user_id"] = user.id
    request.session["email"] = user.email
    request.session["role"] = user.role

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
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=400, detail="Invalid credentials")

    request.session["user_id"] = user.id
    request.session["email"] = user.email
    request.session["role"] = user.role

    resp = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    set_session(resp, user)
    return resp

@router.get("/logout")
def logout(request: Request):
    request.session.clear()
    resp = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    resp.delete_cookie("session")
    return resp
