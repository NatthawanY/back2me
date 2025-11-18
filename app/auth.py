from fastapi import Request
from passlib.context import CryptContext
from typing import Optional

from .database import SessionLocal
from . import models

pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def get_current_user(request: Request) -> Optional[models.User]:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    db = SessionLocal()
    try:
        return db.query(models.User).filter(models.User.id == user_id).first()
    finally:
        db.close()


def get_current_admin(request: Request) -> Optional[models.User]:
    user = get_current_user(request)
    if user and user.role == models.Role.ADMIN:
        return user
    return None
