from typing import Annotated
from fastapi import APIRouter, Depends, Request, HTTPException, status, Form, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from pymongo.database import Database
from datetime import datetime

from app.db.mongo import get_db
from app.schemas.petitions import PetitionCreate, PetitionUpdate, PetitionOut, SignatureOut

router = APIRouter(prefix="/petitions", tags=["petitions"])
templates = Jinja2Templates(directory="app/templates")

DbDep = Annotated[Database, Depends(get_db)]


def get_current_user(request: Request, db: Database) -> dict | None:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return db["users"].find_one({"_id": user_id})


def require_user_session(request: Request, db: Database) -> dict:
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
    if current == "open" and new == "closed":
        return True
    return False


@router.get("/", response_class=HTMLResponse)
def list_petitions(
        request: Request,
        db: DbDep,
        status: str | None = Query(default=None, description="Filter by status: open|closed"),
        q: str | None = Query(default=None, description="Full-text search"),
        page: int = Query(default=1, ge=1),
        size: int = Query(default=10, ge=1, le=100),
):
    petitions_col = db["petitions"]

    # Pagination math
    skip = (page - 1) * size

    if q:
        flt = {"$text": {"$search": q}}
        total = petitions_col.count_documents(flt)

        cursor = (
            petitions_col.find(
                flt,
                {"score": {"$meta": "textScore"}, "title": 1, "description": 1, "status": 1},
            )
            .sort([("score", {"$meta": "textScore"})])
            .skip(skip)
            .limit(size)
        )
        items = list(cursor)

        pages = max(1, (total + size - 1) // size)
        start = 0 if total == 0 else skip + 1
        end = min(skip + size, total)

        return templates.TemplateResponse(
            "petitions/list.html",
            {
                "request": request,
                "items": items,
                "search_mode": True,
                "q": q,
                "status": None,
                "page": page,
                "size": size,
                "total": total,
                "pages": pages,
                "start": start,
                "end": end,
            },
        )

    # Normal listing (no q)
    flt = {}
    if status:
        flt["status"] = status

    total = petitions_col.count_documents(flt)

    cursor = (
        petitions_col.find(
            flt,
            {"title": 1, "description": 1, "status": 1},
        )
        .sort([("_id", -1)])
        .skip(skip)
        .limit(size)
    )
    items = list(cursor)

    pages = max(1, (total + size - 1) // size)
    start = 0 if total == 0 else skip + 1
    end = min(skip + size, total)

    return templates.TemplateResponse(
        "petitions/list.html",
        {
            "request": request,
            "items": items,
            "search_mode": False,
            "q": None,
            "status": status,
            "page": page,
            "size": size,
            "total": total,
            "pages": pages,
            "start": start,
            "end": end,
        },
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
    petitions_col = db["petitions"]

    # Get next ID
    max_id_doc = petitions_col.find_one(sort=[("_id", -1)])
    next_id = (max_id_doc["_id"] + 1) if max_id_doc else 1

    petition = {
        "_id": next_id,
        "title": title,
        "description": description,
        "status": "open",
        "author_id": user["_id"],
        "created_at": datetime.utcnow(),
    }
    petitions_col.insert_one(petition)

    return RedirectResponse(url="/petitions/", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{petition_id}", response_class=HTMLResponse)
def petition_detail(
        petition_id: int,
        request: Request,
        db: DbDep,
        dup: int | None = Query(default=None, description="Duplicate-sign flag"),
):
    petitions_col = db["petitions"]
    signatures_col = db["signatures"]

    obj = petitions_col.find_one({"_id": petition_id})
    if not obj:
        raise HTTPException(status_code=404, detail="Not found")

    # Fetch signatures
    signatures = list(
        signatures_col.find({"petition_id": petition_id}).sort("_id", -1)
    )
    sign_count = signatures_col.count_documents({"petition_id": petition_id})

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
    petitions_col = db["petitions"]
    signatures_col = db["signatures"]

    obj = petitions_col.find_one({"_id": petition_id})
    if not obj:
        raise HTTPException(status_code=404, detail="Not found")

    # Delete petition and all its signatures
    signatures_col.delete_many({"petition_id": petition_id})
    petitions_col.delete_one({"_id": petition_id})

    return RedirectResponse(url="/petitions/", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/api", response_model=PetitionOut)
def api_create(payload: PetitionCreate, db: DbDep):
    users_col = db["users"]
    petitions_col = db["petitions"]

    user = users_col.find_one({"email": "api@user"})
    if not user:
        max_id_doc = users_col.find_one(sort=[("_id", -1)])
        next_id = (max_id_doc["_id"] + 1) if max_id_doc else 1
        user = {
            "_id": next_id,
            "email": "api@user",
            "full_name": "API User",
            "role": "user",
            "password_hash": "",
        }
        users_col.insert_one(user)

    # Create petition
    max_id_doc = petitions_col.find_one(sort=[("_id", -1)])
    next_id = (max_id_doc["_id"] + 1) if max_id_doc else 1

    petition = {
        "_id": next_id,
        "title": payload.title,
        "description": payload.description,
        "status": "open",
        "author_id": user["_id"],
        "created_at": datetime.utcnow(),
    }
    petitions_col.insert_one(petition)

    return PetitionOut(
        id=petition["_id"],
        title=petition["title"],
        description=petition["description"],
        status=petition["status"],
        author_id=petition["author_id"]
    )


@router.get("/api/{petition_id}", response_model=PetitionOut)
def api_read(petition_id: int, db: DbDep):
    petitions_col = db["petitions"]
    obj = petitions_col.find_one({"_id": petition_id})
    if not obj:
        raise HTTPException(status_code=404, detail="Not found")

    return PetitionOut(
        id=obj["_id"],
        title=obj["title"],
        description=obj["description"],
        status=obj["status"],
        author_id=obj["author_id"]
    )


@router.put("/api/{petition_id}", response_model=PetitionOut)
def api_update(petition_id: int, payload: PetitionUpdate, db: DbDep):
    petitions_col = db["petitions"]
    obj = petitions_col.find_one({"_id": petition_id})
    if not obj:
        raise HTTPException(status_code=404, detail="Not found")

    # Build update document
    update_doc = {}
    if payload.title is not None:
        update_doc["title"] = payload.title
    if payload.description is not None:
        update_doc["description"] = payload.description
    if payload.status is not None:
        update_doc["status"] = payload.status

    if update_doc:
        petitions_col.update_one({"_id": petition_id}, {"$set": update_doc})
        obj = petitions_col.find_one({"_id": petition_id})

    return PetitionOut(
        id=obj["_id"],
        title=obj["title"],
        description=obj["description"],
        status=obj["status"],
        author_id=obj["author_id"]
    )


@router.delete("/api/{petition_id}", response_model=PetitionOut)
def api_delete(petition_id: int, db: DbDep):
    petitions_col = db["petitions"]
    signatures_col = db["signatures"]

    obj = petitions_col.find_one({"_id": petition_id})
    if not obj:
        raise HTTPException(status_code=404, detail="Not found")

    result = PetitionOut(
        id=obj["_id"],
        title=obj["title"],
        description=obj["description"],
        status=obj["status"],
        author_id=obj["author_id"]
    )

    # Delete signatures and petition
    signatures_col.delete_many({"petition_id": petition_id})
    petitions_col.delete_one({"_id": petition_id})

    return result


@router.post("/{petition_id}/sign")
def sign_petition(petition_id: int, request: Request, db: DbDep):
    # NOTE: must be logged in to sign
    user = require_user_session(request, db)
    petitions_col = db["petitions"]
    signatures_col = db["signatures"]

    petition = petitions_col.find_one({"_id": petition_id})
    if not petition:
        raise HTTPException(status_code=404, detail="Not found")

    # Disallow signing closed petitions
    if petition["status"] == "closed":
        raise HTTPException(status_code=400, detail="This petition is closed and cannot be signed.")

    # Prevent duplicate signatures
    existing = signatures_col.find_one({
        "petition_id": petition["_id"],
        "user_id": user["_id"]
    })
    if existing:
        return RedirectResponse(url=f"/petitions/{petition_id}?dup=1", status_code=status.HTTP_303_SEE_OTHER)

    # Create signature
    max_id_doc = signatures_col.find_one(sort=[("_id", -1)])
    next_id = (max_id_doc["_id"] + 1) if max_id_doc else 1

    sig = {
        "_id": next_id,
        "petition_id": petition["_id"],
        "user_id": user["_id"],
        "signer_name": user.get("full_name") or user["email"],
        "created_at": datetime.utcnow(),
    }
    signatures_col.insert_one(sig)

    return RedirectResponse(url=f"/petitions/{petition_id}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{petition_id}/api/signatures", response_model=list[SignatureOut])
def api_list_signatures(petition_id: int, db: DbDep):
    petitions_col = db["petitions"]
    signatures_col = db["signatures"]

    petition = petitions_col.find_one({"_id": petition_id})
    if not petition:
        raise HTTPException(status_code=404, detail="Not found")

    signatures = list(signatures_col.find({"petition_id": petition_id}))

    return [
        SignatureOut(
            id=sig["_id"],
            petition_id=sig["petition_id"],
            user_id=sig.get("user_id"),
            signer_name=sig["signer_name"]
        )
        for sig in signatures
    ]


@router.post("/{petition_id}/api/signatures", response_model=SignatureOut)
def api_create_signature(petition_id: int, request: Request, db: DbDep, signer_name: str = Form(...),
                         email: str = Form("")):
    user = require_user_session(request, db)
    petitions_col = db["petitions"]
    signatures_col = db["signatures"]

    petition = petitions_col.find_one({"_id": petition_id})
    if not petition:
        raise HTTPException(status_code=404, detail="Not found")

    # Disallow signing closed petitions
    if petition["status"] == "closed":
        raise HTTPException(status_code=400, detail="This petition is closed and cannot be signed.")

    # One-signature-per-user guard
    dup = signatures_col.find_one({"petition_id": petition_id, "user_id": user["_id"]})
    if dup:
        raise HTTPException(status_code=400, detail="You have already signed this petition.")

    # Create signature
    max_id_doc = signatures_col.find_one(sort=[("_id", -1)])
    next_id = (max_id_doc["_id"] + 1) if max_id_doc else 1

    sig = {
        "_id": next_id,
        "petition_id": petition_id,
        "user_id": user["_id"],
        "signer_name": user.get("full_name") or user["email"],
        "created_at": datetime.utcnow(),
    }
    signatures_col.insert_one(sig)

    return SignatureOut(
        id=sig["_id"],
        petition_id=sig["petition_id"],
        user_id=sig["user_id"],
        signer_name=sig["signer_name"]
    )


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
    petitions_col = db["petitions"]

    obj = petitions_col.find_one({"_id": petition_id})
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
    petitions_col = db["petitions"]

    obj = petitions_col.find_one({"_id": petition_id})
    if not obj:
        raise HTTPException(status_code=404, detail="Not found")

    # Validate status value and transition
    valid_values = {"open", "closed"}
    if new_status not in valid_values:
        raise HTTPException(status_code=400, detail="Invalid status value")
    if not is_valid_status_transition(obj["status"], new_status):
        raise HTTPException(status_code=400, detail="Illegal status transition")

    # Update petition
    petitions_col.update_one(
        {"_id": petition_id},
        {"$set": {
            "title": title,
            "description": description,
            "status": new_status
        }}
    )

    return RedirectResponse(
        url=f"/petitions/{petition_id}",
        status_code=status.HTTP_303_SEE_OTHER
    )
