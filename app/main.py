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

# ------------------------
# Database / Models
# ------------------------
from .database import SessionLocal, engine  # รองรับ Postgres
from .models import Base, User, Item

# ------------------------
# ตั้งค่าโฟลเดอร์
# ------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "app" / "templates"
STATIC_DIR = BASE_DIR / "app" / "static"
UPLOAD_DIR = STATIC_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# ------------------------
# Auto-create tables (Postgres OK)
# ------------------------
Base.metadata.create_all(bind=engine)

# ------------------------
# FastAPI app
# ------------------------
app = FastAPI()

SECRET_KEY = "back2me-super-secret-key-change-this"
app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    session_cookie="back2me_session",
)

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
def get_current_user(request: Request, db: Session):
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return db.query(User).filter(User.id == user_id).first()

# ------------------------
# หน้าแรก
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
        "index.html", {"request": request, "items": items, "user": user}
    )

# ------------------------
# Register
# ------------------------
@app.get("/register", response_class=HTMLResponse)
def register_form(request: Request):
    return templates.TemplateResponse(
        "register.html", {"request": request, "error": None, "user": None}
    )

@app.post("/register")
def register(request: Request, email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": "อีเมลนี้มีผู้ใช้แล้ว", "user": None},
        )

    user = User(email=email, hashed_password=password)
    db.add(user)
    db.commit()
    db.refresh(user)

    request.session["user_id"] = user.id
    return RedirectResponse("/", status_code=303)

# ------------------------
# Login
# ------------------------
@app.get("/login")
def login_form(request: Request):
    return templates.TemplateResponse(
        "login.html", {"request": request, "error": None, "user": None}
    )

@app.post("/login")
def login(request: Request, email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email).first()

    if not user or user.hashed_password != password:
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "อีเมลหรือรหัสผ่านไม่ถูกต้อง", "user": None},
        )

    request.session["user_id"] = user.id
    return RedirectResponse("/", status_code=303)

@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=303)

# ------------------------
# Dashboard
# ------------------------
@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)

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
        {"request": request, "user": user, "lost_items": lost_items, "found_items": found_items},
    )

# ------------------------
# Upload helper
# ------------------------
def save_upload_image(file: UploadFile | None):
    if not file or file.filename == "":
        return None

    ext = os.path.splitext(file.filename)[1] or ".jpg"
    filename = f"img_{os.urandom(8).hex()}{ext}"
    dest = UPLOAD_DIR / filename

    with dest.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    return f"/static/uploads/{filename}"

# ------------------------
# Report Lost
# ------------------------
@app.get("/report-lost", response_class=HTMLResponse)
def report_lost_form(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", 303)

    return templates.TemplateResponse(
        "report_lost.html", {"request": request, "user": user}
    )

@app.post("/report-lost")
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
        return RedirectResponse("/login", 303)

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

    return RedirectResponse("/dashboard", 303)

# ------------------------
# Report Found
# ------------------------
@app.get("/report-found", response_class=HTMLResponse)
def report_found_form(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    return templates.TemplateResponse(
        "report_found.html", {"request": request, "user": user}
    )

@app.post("/report-found")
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

    # ชื่อผู้รายงาน
    if user:
        display_name = user.email
    else:
        display_name = reporter_name or "ผู้ไม่ประสงค์ออกนาม"

    if show_name == "yes":
        desc = f"[พบโดย {display_name}] {description}"
    else:
        desc = f"[ผู้ไม่ประสงค์ออกนาม] {description}"

    image_url = save_upload_image(image)

    item = Item(
        type="FOUND",
        status="FOUND",
        category=category,
        description=desc,
        location=location,
        date_str=date_str,
        storage_location=storage_location,
        image_url=image_url,
        reported_by_id=user.id if user else None,
    )

    db.add(item)
    db.commit()

    return RedirectResponse("/", 303)

# ------------------------
# รายละเอียด LOST / FOUND
# ------------------------
@app.get("/lost/{item_id}", response_class=HTMLResponse)
def lost_detail(item_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    item = db.query(Item).filter(Item.id == item_id, Item.type == "LOST").first()
    if not item:
        raise HTTPException(404, "ไม่พบรายการนี้")

    return templates.TemplateResponse(
        "lost_detail.html", {"request": request, "user": user, "item": item}
    )

@app.get("/found/{item_id}", response_class=HTMLResponse)
def found_detail(item_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    item = db.query(Item).filter(Item.id == item_id, Item.type == "FOUND").first()
    if not item:
        raise HTTPException(404, "ไม่พบรายการนี้")

    return templates.TemplateResponse(
        "found_detail.html", {"request": request, "user": user, "item": item}
    )

# ------------------------
# Claim Lost
# ------------------------
@app.post("/lost/{item_id}/resolve")
def resolve_lost_item(item_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", 303)

    item = (
        db.query(Item)
        .filter(Item.id == item_id, Item.type == "LOST", Item.reported_by_id == user.id)
        .first()
    )
    if not item:
        raise HTTPException(404, "ไม่พบรายการของหายนี้")

    item.status = "CLAIMED"
    db.commit()

    return RedirectResponse("/dashboard", 303)

# ------------------------
# Delete Lost
# ------------------------
@app.post("/lost/{item_id}/delete")
def delete_lost_item(item_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", 303)

    item = (
        db.query(Item)
        .filter(Item.id == item_id, Item.type == "LOST", Item.reported_by_id == user.id)
        .first()
    )
    if not item:
        raise HTTPException(404, "ไม่พบรายการของหายนี้")

    # ลบรูป (optional)
    if item.image_url and item.image_url.startswith("/static/uploads/"):
        img = BASE_DIR / "app" / item.image_url.lstrip("/")
        if img.exists():
            try:
                img.unlink()
            except:
                pass

    db.delete(item)
    db.commit()

    return RedirectResponse("/dashboard", 303)
