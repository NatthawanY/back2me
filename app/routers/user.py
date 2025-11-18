from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from uuid import uuid4

from ..database import get_db
from .. import models
from ..auth import hash_password, verify_password, get_current_user

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


@router.get("/register")
def register_form(request: Request):
    return templates.TemplateResponse("register.html", {"request": request})


@router.post("/register")
def register(
    request: Request,
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    existing = db.query(models.User).filter(models.User.email == email).first()
    if existing:
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": "อีเมลนี้มีผู้ใช้งานแล้ว"},
        )

    user = models.User(
        name=name,
        email=email,
        password_hash=hash_password(password),
        role=models.Role.USER,
    )
    db.add(user)
    db.commit()
    request.session["user_id"] = user.id
    return RedirectResponse(url="/dashboard", status_code=303)


@router.get("/login")
def login_form(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})


@router.post("/login")
def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = db.query(models.User).filter(models.User.email == email).first()
    if not user or not verify_password(password, user.password_hash):
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "อีเมลหรือรหัสผ่านไม่ถูกต้อง"},
        )
    request.session["user_id"] = user.id
    return RedirectResponse(url="/dashboard", status_code=303)


@router.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/", status_code=303)


@router.get("/lost/report")
def report_lost_form(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    return templates.TemplateResponse("report_lost.html", {"request": request, "user": user})


@router.post("/lost/report")
def report_lost_submit(
    request: Request,
    category: str = Form(...),
    description: str = Form(...),
    location: str = Form(...),
    date_str: str = Form(...),
    db: Session = Depends(get_db),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    item = models.Item(
        type=models.ItemType.LOST,
        status=models.ItemStatus.LOST,
        category=category,
        description=description,
        location=location,
        date_str=date_str,
        reported_by_id=user.id,
    )
    db.add(item)
    db.commit()
    return RedirectResponse(url="/dashboard?lost_success=1", status_code=303)


@router.get("/dashboard")
def dashboard(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    my_lost = (
        db.query(models.Item)
        .filter(
            models.Item.reported_by_id == user.id,
            models.Item.type == models.ItemType.LOST,
        )
        .order_by(models.Item.created_at.desc())
        .all()
    )
    my_found = (
        db.query(models.Item)
        .filter(
            models.Item.reported_by_id == user.id,
            models.Item.type == models.ItemType.FOUND,
        )
        .order_by(models.Item.created_at.desc())
        .all()
    )

    return templates.TemplateResponse(
        "dashboard.html",
        {"request": request, "user": user, "my_lost": my_lost, "my_found": my_found},
    )


@router.get("/found/{item_id}")
def found_detail(item_id: str, request: Request, db: Session = Depends(get_db)):
    item = db.query(models.Item).filter(models.Item.id == item_id).first()
    user = get_current_user(request)
    if not item:
        return RedirectResponse(url="/", status_code=303)
    return templates.TemplateResponse(
        "found_detail.html",
        {"request": request, "item": item, "user": user},
    )


@router.post("/found/{item_id}/claim")
def claim_item(item_id: str, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    item = db.query(models.Item).filter(models.Item.id == item_id).first()
    if not item or item.status != models.ItemStatus.FOUND:
        return RedirectResponse(url="/dashboard", status_code=303)

    claim_code = "BK2ME-" + str(uuid4()).split("-")[0].upper()
    item.claim_code = claim_code
    item.status = models.ItemStatus.PENDING_PICKUP
    item.claimed_by_id = user.id
    db.commit()
    db.refresh(item)

    return templates.TemplateResponse(
        "found_detail.html",
        {
            "request": request,
            "item": item,
            "user": user,
            "claim_code": claim_code,
        },
    )
