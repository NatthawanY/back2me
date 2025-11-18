from fastapi import (
    FastAPI,
    Request,
    Depends,
    Form,
    UploadFile,
    File,
    HTTPException,
)
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy.orm import Session
from pathlib import Path
import shutil
import os

from .database import SessionLocal, engine
from .models import Base, User, Item

# ------------------------
# ตั้งค่าโฟลเดอร์พื้นฐาน
# ------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "app" / "templates"
STATIC_DIR = BASE_DIR / "app" / "static"
UPLOAD_DIR = STATIC_DIR / "uploads"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# ------------------------
# สร้าง DB ถ้ายังไม่มี
# ------------------------
Base.metadata.create_all(bind=engine)

# ------------------------
# สร้าง FastAPI app
# ------------------------
app = FastAPI()

# 🔐 ใช้ SECRET_KEY คงที่ จะได้ไม่หลุด login ทุกครั้งที่รันใหม่
SECRET_KEY = "back2me-super-secret-key-change-this"
app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    session_cookie="back2me_session",
)

# mount static & templates
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)


# ------------------------
# Dependency: DB session
# ------------------------
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ------------------------
# Helper: current user
# ------------------------
def get_current_user(request: Request, db: Session) -> User | None:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return db.query(User).filter(User.id == user_id).first()


# ------------------------
# หน้าแรก: ฟีดของที่มีคนพบ
# ------------------------
@app.get("/", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)

    items = (
        db.query(Item)
        .filter(Item.type == "FOUND")
        .order_by(Item.id.desc())
        .all()
    )

    return templates.TemplateResponse(
        "index.html",
        {"request": request, "items": items, "user": user},
    )


# ------------------------
# สมัครสมาชิก
# ------------------------
@app.get("/register", response_class=HTMLResponse)
def register_form(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    return templates.TemplateResponse(
        "register.html", {"request": request, "user": user, "error": None}
    )


@app.post("/register", response_class=HTMLResponse)
def register(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        return templates.TemplateResponse(
            "register.html",
            {
                "request": request,
                "user": None,
                "error": "อีเมลนี้มีผู้ใช้แล้ว",
            },
        )

    # 👇 เก็บ password ไว้ใน field hashed_password (ตอนนี้ยังไม่ได้ hash จริง ๆ)
    user = User(email=email, hashed_password=password)
    db.add(user)
    db.commit()
    db.refresh(user)

    request.session["user_id"] = user.id

    return RedirectResponse(url="/", status_code=303)


# ------------------------
# เข้าสู่ระบบ / ออกจากระบบ
# ------------------------
@app.get("/login", response_class=HTMLResponse)
def login_form(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if user:
        return RedirectResponse(url="/", status_code=303)

    return templates.TemplateResponse(
        "login.html", {"request": request, "user": None, "error": None}
    )


@app.post("/login", response_class=HTMLResponse)
def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    # 👉 หา user จาก email ก่อน
    user = db.query(User).filter(User.email == email).first()

    # แล้วค่อยเช็ก password ใน Python (ไม่อ้าง User.password อีกต่อไป)
    if not user or user.hashed_password != password:
        return templates.TemplateResponse(
            "login.html",
            {
                "request": request,
                "user": None,
                "error": "อีเมลหรือรหัสผ่านไม่ถูกต้อง",
            },
        )

    request.session["user_id"] = user.id
    return RedirectResponse(url="/", status_code=303)


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/", status_code=303)


# ------------------------
# Dashboard: ของของฉัน
# ------------------------
@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    lost_items = (
        db.query(Item)
        .filter(Item.type == "LOST", Item.reported_by_id == user.id)
        .order_by(Item.id.desc())
        .all()
    )
    found_items = (
        db.query(Item)
        .filter(Item.type == "FOUND", Item.reported_by_id == user.id)
        .order_by(Item.id.desc())
        .all()
    )

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "user": user,
            "lost_items": lost_items,
            "found_items": found_items,
        },
    )


# ------------------------
# Helper: บันทึกรูป
# ------------------------
def save_upload_image(file: UploadFile | None) -> str | None:
    if not file:
        return None
    if file.filename == "":
        return None

    ext = os.path.splitext(file.filename)[1] or ".jpg"
    dest_name = f"img_{os.urandom(8).hex()}{ext}"
    dest_path = UPLOAD_DIR / dest_name

    with dest_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    return f"/static/uploads/{dest_name}"


# ------------------------
# แจ้งของหาย (GET/POST)
# ------------------------
@app.get("/report-lost", response_class=HTMLResponse)
def report_lost_form(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    return templates.TemplateResponse(
        "report_lost.html", {"request": request, "user": user}
    )


@app.post("/report-lost", response_class=HTMLResponse)
async def report_lost(
    request: Request,
    category: str = Form(...),
    description: str = Form(...),
    location: str = Form(...),
    date_str: str = Form(...),
    image: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    image_url = save_upload_image(image)

    item = Item(
        type="LOST",
        status="LOST",
        category=category,
        description=description,
        location=location,
        date_str=date_str,
        image_url=image_url,
        reported_by_id=user.id,
    )
    db.add(item)
    db.commit()

    return RedirectResponse("/dashboard", status_code=303)


# ------------------------
# แจ้งของที่พบ (GET/POST)
# ------------------------
@app.get("/report-found", response_class=HTMLResponse)
def report_found_form(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    return templates.TemplateResponse(
        "report_found.html", {"request": request, "user": user}
    )


@app.post("/report-found", response_class=HTMLResponse)
async def report_found(
    request: Request,
    category: str = Form(...),
    description: str = Form(...),
    location: str = Form(...),
    date_str: str = Form(...),
    storage_location: str = Form(...),
    reporter_name: str | None = Form(default=None),
    show_name: str = Form(default="no"),
    image: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)

    # ถ้า login อยู่ ใช้ชื่อ user; ถ้าไม่ แถมชื่อ/ไม่ชื่อใน description เลย (ง่ายสุด)
    display_name = None
    if user:
        display_name = getattr(user, "name", None) or user.email
    elif reporter_name:
        display_name = reporter_name

    if display_name:
        if show_name == "yes":
            description_with_name = f"[พบโดย {display_name}] {description}"
        else:
            description_with_name = f"[ผู้ไม่ประสงค์ออกนาม] {description}"
    else:
        description_with_name = "[ผู้ไม่ประสงค์ออกนาม] " + description

    image_url = save_upload_image(image)

    item = Item(
        type="FOUND",
        status="FOUND",
        category=category,
        description=description_with_name,
        location=location,
        date_str=date_str,
        storage_location=storage_location,
        image_url=image_url,
        reported_by_id=user.id if user else None,
    )
    db.add(item)
    db.commit()

    return RedirectResponse("/", status_code=303)


# ------------------------
# รายละเอียดของหาย / ของที่พบ
# ------------------------
@app.get("/lost/{item_id}", response_class=HTMLResponse)
def lost_detail(item_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    item = (
        db.query(Item)
        .filter(Item.id == item_id, Item.type == "LOST")
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="ไม่พบรายการนี้")

    return templates.TemplateResponse(
        "lost_detail.html",
        {"request": request, "user": user, "item": item},
    )


@app.get("/found/{item_id}", response_class=HTMLResponse)
def found_detail(item_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    item = (
        db.query(Item)
        .filter(Item.id == item_id, Item.type == "FOUND")
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="ไม่พบรายการนี้")

    return templates.TemplateResponse(
        "found_detail.html",
        {"request": request, "user": user, "item": item},
    )


# ------------------------
# ✅ ทำเครื่องหมายว่า "ได้คืนแล้ว"
# ------------------------
@app.post("/lost/{item_id}/resolve")
def resolve_lost_item(
    item_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    item = (
        db.query(Item)
        .filter(
            Item.id == item_id,
            Item.type == "LOST",
            Item.reported_by_id == user.id,
        )
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="ไม่พบรายการของหายนี้")

    item.status = "CLAIMED"
    db.commit()

    return RedirectResponse("/dashboard", status_code=303)


# ------------------------
# 🗑 ลบโพสต์ของหาย
# ------------------------
@app.post("/lost/{item_id}/delete")
def delete_lost_item(
    item_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

    item = (
        db.query(Item)
        .filter(
            Item.id == item_id,
            Item.type == "LOST",
            Item.reported_by_id == user.id,
        )
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="ไม่พบรายการของหายนี้")

    # ถ้ามีรูป ก็ลบไฟล์ทิ้งด้วย (optional)
    if item.image_url and item.image_url.startswith("/static/uploads/"):
        img_path = BASE_DIR / "app" / item.image_url.lstrip("/")
        if img_path.exists():
            try:
                img_path.unlink()
            except Exception:
                pass

    db.delete(item)
    db.commit()

    return RedirectResponse("/dashboard", status_code=303)
