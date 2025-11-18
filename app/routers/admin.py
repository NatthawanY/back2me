from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from datetime import datetime, timedelta

from ..database import get_db
from .. import models
from ..auth import get_current_admin, verify_password

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


@router.get("/admin/login")
def admin_login_form(request: Request):
    return templates.TemplateResponse("admin_login.html", {"request": request})


@router.post("/admin/login")
def admin_login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = db.query(models.User).filter(models.User.email == email).first()
    if (
        not user
        or user.role != models.Role.ADMIN
        or not verify_password(password, user.password_hash)
    ):
        return templates.TemplateResponse(
            "admin_login.html",
            {"request": request, "error": "บัญชีหรือรหัสผ่านไม่ถูกต้อง หรือไม่ใช่ Admin"},
        )
    request.session["user_id"] = user.id
    return RedirectResponse(url="/admin", status_code=303)


@router.get("/admin")
def admin_dashboard(request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)

    pending = (
        db.query(models.Item)
        .filter(models.Item.status == models.ItemStatus.PENDING_PICKUP)
        .all()
    )
    return templates.TemplateResponse(
        "admin_dashboard.html",
        {"request": request, "admin": admin, "pending": pending},
    )


@router.post("/admin/verify")
def admin_verify(
    request: Request,
    claim_code: str = Form(...),
    db: Session = Depends(get_db),
):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)

    item = db.query(models.Item).filter(models.Item.claim_code == claim_code).first()
    if not item:
        return templates.TemplateResponse(
            "admin_verify.html",
            {"request": request, "admin": admin, "error": "ไม่พบรายการที่มีรหัสนี้"},
        )

    return templates.TemplateResponse(
        "admin_verify.html",
        {"request": request, "admin": admin, "item": item},
    )


@router.post("/admin/verify/confirm")
def admin_confirm_pickup(
    request: Request,
    item_id: str = Form(...),
    db: Session = Depends(get_db),
):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)

    item = db.query(models.Item).filter(models.Item.id == item_id).first()
    if not item:
        return RedirectResponse(url="/admin", status_code=303)

    item.status = models.ItemStatus.CLAIMED
    db.commit()
    return RedirectResponse(url="/admin", status_code=303)


@router.get("/admin/expired")
def admin_expired(request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)

    one_year_ago = datetime.utcnow() - timedelta(days=365)
    expired = (
        db.query(models.Item)
        .filter(
            models.Item.status == models.ItemStatus.FOUND,
            models.Item.created_at < one_year_ago,
        )
        .all()
    )
    return templates.TemplateResponse(
        "admin_expired.html",
        {"request": request, "admin": admin, "expired": expired},
    )


@router.post("/admin/expired/action")
def admin_expired_action(
    request: Request,
    item_id: str = Form(...),
    action: str = Form(...),  # DONATED / DISPOSED
    db: Session = Depends(get_db),
):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=303)

    item = db.query(models.Item).filter(models.Item.id == item_id).first()
    if not item:
        return RedirectResponse(url="/admin/expired", status_code=303)

    if action == "DONATED":
        item.status = models.ItemStatus.DONATED
    elif action == "DISPOSED":
        item.status = models.ItemStatus.DISPOSED

    db.commit()
    return RedirectResponse(url="/admin/expired", status_code=303)
