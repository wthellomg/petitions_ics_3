from typing import Annotated
from fastapi import APIRouter, Depends, Request, HTTPException, status, Form, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.petition import Petition, PetitionStatus
from app.models.user import User
from app.models.signature import Signature
from app.schemas.petitions import PetitionCreate, PetitionUpdate, PetitionOut, SignatureOut

router = APIRouter(prefix="/petitions", tags=["petitions"])
templates = Jinja2Templates(directory="app/templates")

DbDep = Annotated[Session, Depends(get_db)]


def get_current_user(request: Request, db: Session) -> User | None:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return db.get(User, user_id)


def require_user_session(request: Request, db: Session) -> User:
    user = get_current_user(request, db)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required")
    return user


def is_admin_request(request: Request) -> bool:
    return request.session.get("role") == "admin" and request.session.get("user_id") is not None


def require_admin_session(request: Request):
    if not is_admin_request(request):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin authorization required")


def is_valid_status_transition(current: str, new: str) -> bool:
    if current == new:
        return True
    if current == PetitionStatus.open.value and new == PetitionStatus.closed.value:
        return True
    return False


@router.get("/", response_class=HTMLResponse)
def list_petitions(
        request: Request,
        db: Annotated[Session, Depends(get_db)],
        status: str | None = Query(default=None, description="Filter by status (open|closed)"),
        q: str | None = Query(default=None, description="Search in title and description"),
):
    query = db.query(Petition)
    if status:
        query = query.filter(Petition.status == status)
    if q:
        like = f"%{q}%"
        query = query.filter(
            func.lower(Petition.title).ilike(func.lower(like)) |
            func.lower(Petition.description).ilike(func.lower(like))
        )
    items = query.order_by(Petition.id.desc()).all()
    return templates.TemplateResponse(
        "petitions/list.html",
        {"request": request, "items": items, "status": status, "q": q}
    )


@router.get("/new", response_class=HTMLResponse)
def new_petition_form(request: Request, db: DbDep):
    require_user_session(request, db)
    return templates.TemplateResponse("petitions/new.html", {"request": request})


@router.post("/", response_class=HTMLResponse)
def create_petition(
        request: Request,
        db: DbDep,
        title: str = Form(...),
        description: str = Form(...)
):
    user = require_user_session(request, db)
    obj = Petition(
        title=title,
        description=description,
        author_id=user.id,
        status=PetitionStatus.open.value,
    )
    db.add(obj)
    db.commit()
    return RedirectResponse(url="/petitions/", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{petition_id}", response_class=HTMLResponse)
def petition_detail(
        petition_id: int,
        request: Request,
        db: DbDep,
        dup: int | None = Query(default=None, description="Duplicate-sign flag"),
):
    obj = db.get(Petition, petition_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Not found")

    signatures = (
        db.query(Signature)
        .filter(Signature.petition_id == petition_id)
        .order_by(Signature.id.desc())
        .all()
    )
    sign_count = db.query(Signature).filter(Signature.petition_id == petition_id).count()

    ctx = {
        "request": request,
        "item": obj,
        "signatures": signatures,
        "sign_count": sign_count,
        "error": "You have already signed this petition." if dup else None,
    }
    return templates.TemplateResponse("petitions/detail.html", ctx)


@router.post("/{petition_id}/delete")
def delete_petition(petition_id: int, request: Request, db: DbDep):
    require_admin_session(request)
    obj = db.get(Petition, petition_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(obj)
    db.commit()
    return RedirectResponse(url="/petitions/", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/api", response_model=PetitionOut)
def api_create(payload: PetitionCreate, db: DbDep):
    user = db.query(User).filter(User.email == "api@user").first()
    if not user:
        user = User(email="api@user", full_name="API User", role="user")
        db.add(user)
        db.flush()
    obj = Petition(title=payload.title, description=payload.description, author_id=user.id)
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/api/{petition_id}", response_model=PetitionOut)
def api_read(petition_id: int, db: DbDep):
    obj = db.get(Petition, petition_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Not found")
    return obj


@router.put("/api/{petition_id}", response_model=PetitionOut)
def api_update(petition_id: int, payload: PetitionUpdate, db: DbDep):
    obj = db.get(Petition, petition_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Not found")
    if payload.title is not None:
        obj.title = payload.title
    if payload.description is not None:
        obj.description = payload.description
    if payload.status is not None:
        obj.status = payload.status
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/api/{petition_id}", response_model=PetitionOut)
def api_delete(petition_id: int, db: DbDep):
    obj = db.get(Petition, petition_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(obj)
    db.commit()
    return obj


@router.post("/{petition_id}/sign")
def sign_petition(petition_id: int, request: Request, db: DbDep):
    # NOTE: must be logged in to sign
    user = require_user_session(request, db)

    petition = db.get(Petition, petition_id)
    if not petition:
        raise HTTPException(status_code=404, detail="Not found")

    # NOTE: disallow signing closed petitions
    if petition.status == PetitionStatus.closed.value:
        raise HTTPException(status_code=400, detail="This petition is closed and cannot be signed.")

    # NOTE: prevent duplicate signatures by the same user
    existing = (
        db.query(Signature)
        .filter(Signature.petition_id == petition.id, Signature.user_id == user.id)
        .first()
    )
    if existing:
        return RedirectResponse(url=f"/petitions/{petition_id}?dup=1", status_code=status.HTTP_303_SEE_OTHER)

    sig = Signature(
        petition_id=petition.id,
        user_id=user.id,
        signer_name=user.full_name or user.email,
    )
    db.add(sig)
    db.commit()
    return RedirectResponse(url=f"/petitions/{petition_id}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{petition_id}/api/signatures", response_model=list[SignatureOut])
def api_list_signatures(petition_id: int, db: DbDep):
    petition = db.get(Petition, petition_id)
    if not petition:
        raise HTTPException(status_code=404, detail="Not found")
    return db.query(Signature).filter(Signature.petition_id == petition_id).all()


@router.post("/{petition_id}/api/signatures", response_model=SignatureOut)
def api_create_signature(petition_id: int, request: Request, db: DbDep, signer_name: str = Form(...),
                         email: str = Form("")):
    user = require_user_session(request, db)
    petition = db.get(Petition, petition_id)
    if not petition:
        raise HTTPException(status_code=404, detail="Not found")

    # NOTE: disallow signing closed petitions
    if petition.status == PetitionStatus.closed.value:
        raise HTTPException(status_code=400, detail="This petition is closed and cannot be signed.")

    # NOTE: one-signature-per-user guard
    dup = db.query(Signature).filter(Signature.petition_id == petition_id, Signature.user_id == user.id).first()
    if dup:
        raise HTTPException(status_code=400, detail="You have already signed this petition.")

    sig = Signature(petition_id=petition_id, user_id=user.id, signer_name=user.full_name or user.email)
    db.add(sig)
    db.commit()
    db.refresh(sig)
    return sig


@router.get("/admin/on")
def admin_on():
    resp = RedirectResponse(url="/petitions/", status_code=status.HTTP_303_SEE_OTHER)
    resp.set_cookie(key="admin", value="1", httponly=False)
    return resp


@router.get("/admin/off")
def admin_off():
    resp = RedirectResponse(url="/petitions/", status_code=status.HTTP_303_SEE_OTHER)
    resp.delete_cookie(key="admin")
    return resp


@router.get("/{petition_id}/edit", response_class=HTMLResponse)
def edit_form(petition_id: int, request: Request, db: DbDep):
    require_admin_session(request)
    obj = db.get(Petition, petition_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Not found")
    return templates.TemplateResponse("petitions/edit.html", {"request": request, "item": obj})


@router.post("/{petition_id}/edit")
def edit_submit(
        petition_id: int,
        request: Request,
        db: DbDep,
        title: str = Form(...),
        description: str = Form(...),
        new_status: str = Form(..., alias="status"),
):
    require_admin_session(request)
    obj = db.get(Petition, petition_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Not found")

    # validate value and transition
    valid_values = {s.value for s in PetitionStatus}
    if new_status not in valid_values:
        raise HTTPException(status_code=400, detail="Invalid status value")
    if not is_valid_status_transition(obj.status, new_status):
        raise HTTPException(status_code=400, detail="Illegal status transition")

    obj.title = title
    obj.description = description
    obj.status = new_status
    db.commit()

    return RedirectResponse(
        url=f"/petitions/{petition_id}",
        status_code=status.HTTP_303_SEE_OTHER
    )
