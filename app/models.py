from sqlalchemy import Column, Integer, String, Text, ForeignKey
from sqlalchemy.orm import relationship

from .database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    # 👇 ใช้ชื่อนี้ให้ตรงกับ main.py
    hashed_password = Column(String, nullable=False)
    # เอาไว้เก็บชื่อเล่น/ชื่อจริง แสดงในหน้าเว็บ
    name = Column(String, nullable=True)

    items = relationship("Item", back_populates="reporter")


class Item(Base):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, index=True)

    # LOST หรือ FOUND
    type = Column(String, nullable=False)

    # สถานะ เช่น LOST / FOUND / CLAIMED
    status = Column(String, nullable=False, default="LOST")

    category = Column(String, nullable=True)
    description = Column(Text, nullable=False)
    location = Column(String, nullable=True)

    # เก็บวันที่เป็น string ง่าย ๆ (เช่น "2025-11-18")
    date_str = Column(String, nullable=True)

    # ถ้าเป็นของที่พบ – เก็บไว้ที่ไหน (ห้องสมุด / กองกิจ ฯลฯ)
    storage_location = Column(String, nullable=True)

    # path รูปภาพ เช่น "/static/uploads/xxx.png"
    image_url = Column(String, nullable=True)

    # ใครเป็นคนแจ้ง (FK ไปที่ users.id)
    reported_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    reporter = relationship("User", back_populates="items")
