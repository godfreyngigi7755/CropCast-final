import os
from datetime import datetime
import pandas as pd
from sqlalchemy import create_engine, Column, Integer, String, Float, Date, DateTime
from sqlalchemy.orm import declarative_base, sessionmaker
from flask_login import UserMixin

DB_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "cropcast.db")
DB_URL = f"sqlite:///{DB_FILE}"

Base = declarative_base()
engine = create_engine(DB_URL, echo=False, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

class User(Base, UserMixin):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, nullable=False)
    email = Column(String(120), unique=True, nullable=False)
    password_hash = Column(String(128), nullable=False)
    role = Column(String(20), nullable=False, default="farmer")  # farmer, extension_officer, admin
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

class PriceRecord(Base):
    __tablename__ = "price_records"

    id = Column(Integer, primary_key=True, index=True)
    date = Column(Date, nullable=False)
    crop = Column(String(64), nullable=False, index=True)
    price = Column(Float, nullable=False)
    supply_volume = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    action_type = Column(String(64), nullable=False)
    performed_by = Column(String(64), nullable=False)
    target_user = Column(String(64), nullable=True)
    details = Column(String(256), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    category = Column(String(32), nullable=False)   # 'breakeven_alert' | 'price_update' | 'model_retrained'
    crop = Column(String(64), nullable=True)
    title = Column(String(128), nullable=False)
    body = Column(String(512), nullable=False)
    is_read = Column(Integer, default=0, nullable=False)   # 0=unread, 1=read
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


def init_db():
    os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
    Base.metadata.create_all(bind=engine)


def seed_from_csv(csv_path):
    init_db()
    if not os.path.exists(csv_path):
        return

    with SessionLocal() as session:
        df = pd.read_csv(csv_path, parse_dates=["date"])
        for _, row in df.iterrows():
            existing = session.query(PriceRecord).filter(
                PriceRecord.date == row["date"].date(),
                PriceRecord.crop == row["crop"]
            ).first()
            if existing:
                continue
            record = PriceRecord(
                date=row["date"].date(),
                crop=row["crop"],
                price=float(row["price"]),
                supply_volume=float(row["supply_volume"]),
            )
            session.add(record)
        session.commit()


def seed_default_admin():
    init_db()
    with SessionLocal() as session:
        existing = session.query(User).filter_by(username="admin").first()
        if existing:
            return

        from werkzeug.security import generate_password_hash
        admin = User(
            username="admin",
            email="admin@cropcast.com",
            password_hash=generate_password_hash("admin123"),
            role="admin"
        )
        session.add(admin)
        session.commit()
