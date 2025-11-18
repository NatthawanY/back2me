from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from ..database import get_db
from .. import models
from ..auth import get_current_user

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


@router.get("/")
def home(request: Request, db: Session = Depends(get_db)):
    items = (
        db.query(models.Item)
        .filter(models.Item.type == models.ItemType.FOUND)
        .order_by(models.Item.created_at.desc())
        .limit(10)
        .all()
    )
    user = get_current_user(request)
    return templates.TemplateResponse(
        "home.html",
        {"request": request, "items": items, "user": user},
    )


@router.get("/found/report")
def report_found_form(request: Request):
    return templates.TemplateResponse("report_found.html", {"request": request})


@router.post("/found/report")
def report_found_submit(
    request: Request,
    category: str = Form(...),
    description: str = Form(...),
    location: str = Form(...),
    date_str: str = Form(...),
    storage_location: str = Form(...),
    db: Session = Depends(get_db),
):
    item = models.Item(
        type=models.ItemType.FOUND,
        status=models.ItemStatus.FOUND,
        category=category,
        description=description,
        location=location,
        date_str=date_str,
        storage_location=storage_location,
    )
    db.add(item)
    db.commit()
    return RedirectResponse(url="/?found_success=1", status_code=303)
