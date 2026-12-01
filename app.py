import os, io, csv, json, shutil
from datetime import datetime, date, timedelta
from typing import Optional, List
import jwt, qrcode
from passlib.context import CryptContext
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse, PlainTextResponse, FileResponse, Response
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, Date, DateTime, ForeignKey, Float, Text
from sqlalchemy.orm import sessionmaker, declarative_base, relationship, Session
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader

SQLALCHEMY_DATABASE_URL = "sqlite:///./alierofootball.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(60), unique=True, index=True, nullable=False)
    full_name = Column(String(120), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(40), nullable=False, default="Registration Officer")
    club_id = Column(Integer, ForeignKey("clubs.id"), nullable=True)
    is_active = Column(Integer, default=1)

class Club(Base):
    __tablename__ = "clubs"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), unique=True, nullable=False)
    code = Column(String(3), unique=True, nullable=False)
    category_scope = Column(String(20), default="Both")
    location = Column(String(120), default="Aliero, Kebbi")
    is_suspended = Column(Integer, default=0)
    players = relationship("Player", back_populates="club")

class Player(Base):
    __tablename__ = "players"
    id = Column(Integer, primary_key=True, index=True)
    registration_number = Column(String(20), unique=True, index=True, nullable=False)
    full_name = Column(String(150), nullable=False)
    date_of_birth = Column(Date, nullable=False)
    club_id = Column(Integer, ForeignKey("clubs.id"), nullable=False)
    position = Column(String(10), nullable=False)
    category = Column(String(10), nullable=False)
    phone_number = Column(String(25), nullable=False)
    years_of_experience = Column(Integer, default=0)
    preferred_foot = Column(String(10), default="Right")
    photo_path = Column(String(255), nullable=True)
    registration_date = Column(Date, default=date.today, nullable=False)
    expiry_date = Column(Date, nullable=False)
    status = Column(String(20), default="VALID", nullable=False)
    club = relationship("Club", back_populates="players")
    payment = relationship("Payment", back_populates="player", uselist=False)

class Payment(Base):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True, index=True)
    player_id = Column(Integer, ForeignKey("players.id"), unique=True, nullable=False)
    amount_ngn = Column(Float, default=500.0, nullable=False)
    status = Column(String(20), default="UNPAID", nullable=False)
    payment_reference = Column(String(100), nullable=True)
    payment_date = Column(DateTime, nullable=True)
    recorded_by = Column(String(60), nullable=True)
    player = relationship("Player", back_populates="payment")

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, index=True)
    actor = Column(String(60), nullable=False)
    action = Column(String(80), nullable=False)
    target = Column(String(120), nullable=False)
    details = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)

Base.metadata.create_all(bind=engine)
os.makedirs("uploads/players", exist_ok=True)
os.makedirs("static/assets", exist_ok=True)

SECRET_KEY = os.getenv("AFA_SECRET_KEY", "alierofootball-worldclassqwallo-2026-secret")
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

with SessionLocal() as db:
    if not db.query(User).filter(User.username == "superadmin").first():
        db.add(User(
            username="superadmin",
            full_name="Founder - WorldclassQwallo & AFA",
            password_hash=pwd_context.hash("AFA2026Launch!"),
            role="Super Administrator"
        ))
        db.commit()

def calc_age(dob: date) -> int:
    t = date.today()
    return t.year - dob.year - ((t.month, t.day) < (dob.month, dob.day))

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user = db.query(User).filter(User.username == payload.get("sub"), User.is_active == 1).first()
        if not user:
            raise HTTPException(status_code=401, detail="Invalid session")
        return user
    except Exception:
        raise HTTPException(status_code=401, detail="Please sign in again")

PUBLIC_SITE_URL = os.getenv("PUBLIC_SITE_URL", "https://onrender.com")
NAVY = colors.HexColor("#0B1F3A")
GOLD = colors.HexColor("#E5A93C")
TEAL = colors.HexColor("#2E5B6B")
WHITE = colors.white
CR80_W, CR80_H = 85.6 * mm, 54.0 * mm

def make_qr(reg: str) -> ImageReader:
    qr = qrcode.QRCode(version=1, box_size=8, border=1)
    qr.add_data(f"{PUBLIC_SITE_URL}/?verify={reg}")
    qr.make(fit=True)
    buf = io.BytesIO()
    qr.make_image(fill_color="#0B1F3A", back_color="white").convert("RGB").save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf)

def draw_afa_crest(c, x, y, size, alpha=1.0):
    c.saveState()
    c.setFillAlpha(alpha)
    if os.path.exists("static/assets/afa_crest.png"):
        c.drawImage("static/assets/afa_crest.png", x, y, width=size, height=size, mask="auto", preserveAspectRatio=True)
    else:
        cx, cy, r = x + size / 2, y + size / 2, size / 2
        c.setFillColor(TEAL)
        c.circle(cx, cy, r, fill=1, stroke=0)
        c.setFillColor(WHITE)
        c.circle(cx, cy, r * 0.6, fill=1, stroke=0)
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", max(6, int(size * 0.24)))
        c.drawCentredString(cx, cy - (size * 0.08), "AFA")
    c.restoreState()

def build_pdf(players: list[dict], fmt: str = "pvc") -> io.BytesIO:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    _, page_h = A4
    for idx, p in enumerate(players):
        if idx > 0 and idx % 4 == 0:
            c.showPage()
        y = (page_h - 68 * mm) - ((idx % 4) * 62 * mm)
        x = 15 * mm
        c.setFillColor(WHITE); c.setStrokeColor(NAVY)
        c.roundRect(x, y, CR80_W, CR80_H, 3 * mm, fill=1, stroke=1)
        c.setFillColor(NAVY); c.rect(x, y + CR80_H - 11 * mm, CR80_W, 11 * mm, fill=1, stroke=0)
        c.setFillColor(GOLD); c.rect(x, y + CR80_H - 12 * mm, CR80_W, 1 * mm, fill=1, stroke=0)
        draw_afa_crest(c, x + 3 * mm, y + CR80_H - 10 * mm, 8.5 * mm)
        draw_afa_crest(c, x + 50 * mm, y + 8 * mm, 28 * mm, alpha=0.10)
        c.setFillColor(WHITE); c.setFont("Helvetica-Bold", 7.5)
        c.drawString(x + 13 * mm, y + CR80_H - 5 * mm, "ALIERO FOOTBALL ASSOCIATION")
        c.setFillColor(GOLD); c.setFont("Helvetica-Bold", 6)
        c.drawString(x + 13 * mm, y + CR80_H - 9 * mm, "OFFICIAL PLAYER ID CARD • AFA20")
        c.setFillColor(NAVY); c.rect(x + 4 * mm, y + 5 * mm, 21 * mm, 5 * mm, fill=1, stroke=0)
        c.setFillColor(WHITE); c.setFont("Helvetica-Bold", 6.5)
        c.drawCentredString(x + 14.5 * mm, y + 6.5 * mm, p["registration_number"])
        photo = p.get("photo_path", "").lstrip("/")
        if photo and os.path.exists(photo):
            c.drawImage(photo, x + 4 * mm, y + 11 * mm, width=21 * mm, height=26 * mm, preserveAspectRatio=True)
        dx = x + 28 * mm
        c.setFillColor(NAVY); c.setFont("Helvetica-Bold", 8.5)
        c.drawString(dx, y + 32 * mm, p["full_name"].upper()[:23])
        c.setFont("Helvetica", 7)
        c.drawString(dx, y + 26 * mm, f"Club: {p['club_name'][:22]}")
        c.drawString(dx, y + 20 * mm, f"Pos: {p['position']}  |  Age: {p['age']}")
        c.drawString(dx, y + 14 * mm, f"Category: {p['category']}  |  Exp: {p['expiry_date']}")
        if fmt == "paper":
            c.drawImage(make_qr(p["registration_number"]), x + CR80_W - 14 * mm, y + 4 * mm, width=11 * mm, height=11 * mm)
        else:
            bx = 108 * mm
            c.setFillColor(WHITE); c.roundRect(bx, y, CR80_W, CR80_H, 3 * mm, fill=1, stroke=1)
            c.setFillColor(NAVY); c.rect(bx, y + CR80_H - 9 * mm, CR80_W, 9 * mm, fill=1, stroke=0)
            c.setFillColor(WHITE); c.setFont("Helvetica-Bold", 7)
            c.drawCentredString(bx + CR80_W / 2, y + CR80_H - 6 * mm, "SCAN TO VERIFY PLAYER ELIGIBILITY")
            c.drawImage(make_qr(p["registration_number"]), bx + 5 * mm, y + 12 * mm, width=26 * mm, height=26 * mm)
            c.setFillColor(NAVY); c.setFont("Helvetica", 6)
            c.drawString(bx + 34 * mm, y + 32 * mm, "1. Scan QR code with smartphone.")
            c.drawString(bx + 34 * mm, y + 27 * mm, "2. Confirm VALID status online.")
            c.drawString(bx + 34 * mm, y + 22 * mm, "3. Property of AFA & WorldclassQwallo.")
            c.setFillColor(NAVY); c.rect(bx, y, CR80_W, 8 * mm, fill=1, stroke=0)
            c.setFillColor(GOLD); c.setFont("Helvetica-Bold", 5.5)
            c.drawCentredString(bx + CR80_W / 2, y + 3 * mm, f"Verify at {PUBLIC_SITE_URL}")
    c.save()
    buf.seek(0)
    return buf

app = FastAPI(title="Alierofootball Official Registry")
      
