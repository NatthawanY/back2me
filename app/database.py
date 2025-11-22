# app/database.py
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# ถ้าไม่มี DATABASE_URL (เช่นตอนรันบนเครื่องตัวเอง)
# จะ fallback กลับไปใช้ sqlite เดิม
DEFAULT_SQLITE_URL = "sqlite:///./back2me.db"

DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_SQLITE_URL)

# ถ้าเป็น Render Postgres เขาจะให้ url ประมาณนี้:
# postgres://USER:PASSWORD@HOST:PORT/DBNAME
# แต่ SQLAlchemy อยากได้ postgresql:// แทน
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()
