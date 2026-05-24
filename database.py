from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from models import Base

# Using SQLite for easy local development without installing PostgreSQL servers
import os
import sys

def get_db_path():
    db_name = "solar_app.db"
    if hasattr(sys, '_MEIPASS'):
        # When bundled, we want the DB to be writeable
        # So we might want to keep it in the user's AppData or the folder NEXT to the exe
        # But for this demo, we'll try to find it in the bundled base or the EXE folder
        exe_dir = os.path.dirname(sys.executable)
        return os.path.join(exe_dir, db_name)
    return os.path.join(os.path.abspath("."), db_name)

db_path = get_db_path()
SQLALCHEMY_DATABASE_URL = f"sqlite:///{db_path}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
