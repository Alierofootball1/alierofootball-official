import os
import json
import shutil
import hashlib
import hmac
import secrets
from datetime import datetime, date
from typing import Optional
import jwt
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy import create_engine, Column, Integer, String, Date, DateTime, ForeignKey, Float, Text, inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base, relationship, Session

from pdf_cards import build_afa_id_pdf

SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./alierofootball.db")
if SQLALCHEMY_DATABASE_URL.startswith("postgres://"):
    SQLALCHEMY_DATABASE_URL = SQLALCHEMY_DATABASE_URL.replace("postgres://", "postgresql://", 1)

connect_args = {"check_same_thread": False} if SQLALCHEMY_DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return f"pbkdf2${salt}${dk.hex()}"

def verify_password(plain_password: str, stored_hash: str) -> bool:
    if not stored_hash or not stored_hash.startswith("pbkdf2$"):
        return False
    try:
        _, salt, hex_hash = stored_hash.split("$", 2)
        dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt.encode("utf-8"), 100_000)
        return hmac.compare_digest(dk.hex(), hex_hash)
    except Exception:
        return False

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(60), unique=True, index=True, nullable=False)
    full_name = Column(String(120), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), nullable=False, default="Registration Administrator")
    club_id = Column(Integer, ForeignKey("clubs.id"), nullable=True)
    is_active = Column(Integer, default=1)

class Club(Base):
    __tablename__ = "clubs"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), unique=True, nullable=False)
    code = Column(String(5), unique=True, nullable=False)
    category_scope = Column(String(20), default="Both")
    location = Column(String(120), default="Aliero, Kebbi State")
    founded_year = Column(String(20), default="Unverified")
    history = Column(Text, default="")
    achievements = Column(Text, default="")
    logo_path = Column(String(255), nullable=True)
    is_suspended = Column(Integer, default=0)
    players = relationship("Player", back_populates="club")

class Player(Base):
    __tablename__ = "players"
    id = Column(Integer, primary_key=True, index=True)
    registration_number = Column(String(25), unique=True, index=True, nullable=False)
    full_name = Column(String(150), nullable=False)
    date_of_birth = Column(Date, nullable=False)
    club_id = Column(Integer, ForeignKey("clubs.id"), nullable=False)
    position = Column(String(30), nullable=False)
    category = Column(String(15), nullable=False)
    indigene_lga = Column(String(80), default="Aliero", nullable=False)
    phone_number = Column(String(25), default="", nullable=False)
    years_of_experience = Column(Integer, default=0)
    preferred_foot = Column(String(10), default="Right")
    photo_path = Column(String(255), nullable=True)
    registration_date = Column(Date, default=date.today, nullable=False)
    expiry_date = Column(Date, nullable=False)
    status = Column(String(20), default="ACTIVE", nullable=False)
    club = relationship("Club", back_populates="players")
    history_records = relationship("PlayerHistory", back_populates="player")

class PlayerHistory(Base):
    __tablename__ = "player_history"
    id = Column(Integer, primary_key=True, index=True)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    club_name = Column(String(120), nullable=False)
    position = Column(String(30), nullable=True)
    season_or_period = Column(String(60), nullable=False)
    notes = Column(Text, nullable=True)
    recorded_at = Column(DateTime, default=datetime.utcnow)
    player = relationship("Player", back_populates="history_records")

class Competition(Base):
    __tablename__ = "competitions"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    season = Column(String(40), default="2026")
    format_type = Column(String(40), default="League")
    category = Column(String(20), default="Senior")
    status = Column(String(20), default="ONGOING")
    champion = Column(String(120), default="")
    description = Column(Text, default="")

class Match(Base):
    __tablename__ = "matches"
    id = Column(Integer, primary_key=True, index=True)
    competition_id = Column(Integer, ForeignKey("competitions.id"), nullable=False)
    stage = Column(String(40), default="League Match")
    group_name = Column(String(20), default="")
    home_club_id = Column(Integer, ForeignKey("clubs.id"), nullable=False)
    away_club_id = Column(Integer, ForeignKey("clubs.id"), nullable=False)
    match_date = Column(String(20), nullable=False)
    kickoff_time = Column(String(15), default="16:00")
    venue = Column(String(100), default="Aliero Township Stadium")
    status = Column(String(20), default="SCHEDULED")
    home_score = Column(Integer, default=0)
    away_score = Column(Integer, default=0)
    goalscorers = Column(Text, default="")
    match_report = Column(Text, default="")
    competition = relationship("Competition")
    home_club = relationship("Club", foreign_keys=[home_club_id])
    away_club = relationship("Club", foreign_keys=[away_club_id])

class NewsPost(Base):
    __tablename__ = "news_posts"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(180), nullable=False)
    category = Column(String(50), default="Competition Update")
    summary = Column(Text, nullable=False)
    author = Column(String(80), default="WorldclassQwallo Editorial")
    published_at = Column(DateTime, default=datetime.utcnow)

class ArchiveRecord(Base):
    __tablename__ = "archive_records"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(180), nullable=False)
    year_or_era = Column(String(40), nullable=False)
    category = Column(String(50), default="Tournament Winner")
    verification_status = Column(String(20), default="Unverified")
    details = Column(Text, nullable=False)

class Payment(Base):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True, index=True)
    player_id = Column(Integer, ForeignKey("players.id"), unique=True, nullable=False)
    amount_ngn = Column(Float, default=0.0, nullable=False)
    status = Column(String(20), default="EXEMPT", nullable=False)
    payment_reference = Column(String(100), nullable=True)
    payment_date = Column(DateTime, nullable=True)
    recorded_by = Column(String(60), nullable=True)

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, index=True)
    actor = Column(String(60), nullable=False)
    action = Column(String(80), nullable=False)
    target = Column(String(120), nullable=False)
    details = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)

Base.metadata.create_all(bind=engine)

def run_safe_migrations():
    insp = inspect(engine)
    with engine.begin() as conn:
        if "players" in insp.get_table_names():
            cols = [c["name"] for c in insp.get_columns("players")]
            if "indigene_lga" not in cols:
                conn.execute(text("ALTER TABLE players ADD COLUMN indigene_lga VARCHAR(80) DEFAULT 'Aliero' NOT NULL"))
        if "clubs" in insp.get_table_names():
            ccols = [c["name"] for c in insp.get_columns("clubs")]
            if "founded_year" not in ccols:
                conn.execute(text("ALTER TABLE clubs ADD COLUMN founded_year VARCHAR(20) DEFAULT 'Unverified'"))
            if "history" not in ccols:
                conn.execute(text("ALTER TABLE clubs ADD COLUMN history TEXT DEFAULT ''"))
            if "achievements" not in ccols:
                conn.execute(text("ALTER TABLE clubs ADD COLUMN achievements TEXT DEFAULT ''"))
            if "logo_path" not in ccols:
                conn.execute(text("ALTER TABLE clubs ADD COLUMN logo_path VARCHAR(255)"))

run_safe_migrations()

os.makedirs("uploads/players", exist_ok=True)
os.makedirs("uploads/clubs", exist_ok=True)
os.makedirs("static/assets", exist_ok=True)

SECRET_KEY = os.getenv("AFA_SECRET_KEY", "alierofootball-worldclassqwallo-2026-secret")
REG_PREFIX = os.getenv("AFA_REG_PREFIX", "AFA")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

def calc_age(dob: date) -> int:
    t = date.today()
    return t.year - dob.year - ((t.month, t.day) < (dob.month, dob.day))

def add_three_years(issue_date: date) -> date:
    try:
        return issue_date.replace(year=issue_date.year + 3)
    except ValueError:
        return issue_date.replace(year=issue_date.year + 3, day=28)

def normalize_category(cat: str) -> str:
    c = (cat or "").strip().upper().replace("-", "")
    if c == "U17":
        return "U17"
    return "Senior"

def generate_unique_reg_number(db: Session, club_code: str, custom_reg: Optional[str] = None) -> str:
    if custom_reg and custom_reg.strip():
        candidate = custom_reg.strip().upper()
        if db.query(Player).filter(Player.registration_number == candidate).first():
            raise HTTPException(status_code=400, detail=f"Registration number {candidate} already exists.")
        return candidate

    clean_code = (club_code or "ALR").strip().upper()[:3]
    seq = db.query(Player).count() + 1
    while True:
        candidate = f"{REG_PREFIX}{seq:03d}{clean_code}"
        if not db.query(Player).filter(Player.registration_number == candidate).first():
            return candidate
        seq += 1

def seed_initial_data():
    default_pw = os.getenv("SUPERADMIN_PASSWORD", "AFA2026Launch!")
    with SessionLocal() as db:
        admin = db.query(User).filter(User.username == "superadmin").first()
        if not admin:
            db.add(User(
                username="superadmin",
                full_name="Founder - WorldclassQwallo & AFA",
                password_hash=hash_password(default_pw),
                role="Super Administrator",
            ))
        elif not admin.password_hash.startswith("pbkdf2$"):
            admin.password_hash = hash_password(default_pw)
        db.commit()

        if db.query(Club).count() == 0:
            starter_clubs = [
                ("Gidan Gona FC", "GFC", "Both"),
                ("Aliero United FC", "AUF", "Both"),
                ("Sabon Gari FC", "SGF", "Both"),
                ("Kashin Zama FC", "KZF", "Both"),
                ("Danwarai FC", "DWF", "Both"),
                ("Jiga Birni FC", "JBF", "Both"),
            ]
            for cname, ccode, cscope in starter_clubs:
                db.add(Club(name=cname, code=ccode, category_scope=cscope, location="Aliero, Kebbi State"))
            db.commit()

        if db.query(Competition).count() == 0:
            comps = [
                ("Aliero Premier League", "2026", "League", "Senior", "ONGOING", "Flagship annual league competition of Aliero."),
                ("Aliero Champions League", "2026", "Group + Knockout", "Senior", "UPCOMING", "Elite tournament featuring group stages and knockout rounds."),
                ("Ramadan Cup", "2026", "Group + Knockout", "Senior", "UPCOMING", "Annual Ramadan grassroots tournament across Aliero."),
                ("Maraqi Competition (Babbar Sallah)", "2026", "Knockout", "Senior", "UPCOMING", "Traditional Babbar Sallah festival football competition."),
            ]
            for name, season, fmt, cat, st, desc in comps:
                db.add(Competition(name=name, season=season, format_type=fmt, category=cat, status=st, description=desc))
            db.commit()

        if db.query(NewsPost).count() == 0:
            db.add(NewsPost(
                title="WorldclassQwallo Digital Records System Launches for Aliero Football",
                category="Official Announcement",
                summary="WorldclassQwallo has commenced digital player documentation, club archiving, competition tracking, and AFA ID verification across Aliero, Kebbi State.",
                author="WorldclassQwallo Desk",
            ))
            db.commit()

seed_initial_data()

app = FastAPI(title="WorldclassQwallo — Aliero Grassroots Football Platform")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user = db.query(User).filter(User.username == payload.get("sub"), User.is_active == 1).first()
        if not user:
            raise HTTPException(status_code=401, detail="Invalid session")
        return user
    except Exception:
        raise HTTPException(status_code=401, detail="Please sign in again")

def get_user_from_token_str(token: str, db: Session) -> User:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user = db.query(User).filter(User.username == payload.get("sub"), User.is_active == 1).first()
        if not user:
            raise HTTPException(status_code=401, detail="Invalid session")
        return user
    except Exception:
        raise HTTPException(status_code=401, detail="Unauthorized access")

def require_roles(user: User, allowed_roles: list[str]):
    if user.role not in allowed_roles and user.role != "Super Administrator":
        raise HTTPException(status_code=403, detail=f"Role '{user.role}' is not permitted for this action.")

def log_audit(db: Session, actor: str, action: str, target: str, details: str = ""):
    db.add(AuditLog(actor=actor, action=action, target=target, details=details))
    db.commit()

@app.get("/")
def serve_home():
    return FileResponse("static/index.html")

@app.post("/api/auth/login")
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    uname = form_data.username.strip()
    if uname.lower() in ["superadmin", "worldclassqwallo"]:
        uname = "superadmin"
    user = db.query(User).filter(User.username == uname, User.is_active == 1).first()
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    token = jwt.encode({"sub": user.username, "role": user.role}, SECRET_KEY, algorithm="HS256")
    log_audit(db, user.username, "ADMIN_LOGIN", user.role, "Signed into control panel")
    return {
        "access_token": token,
        "token_type": "bearer",
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
    }

@app.get("/api/public/summary")
def public_summary(db: Session = Depends(get_db)):
    return {
        "total_players": db.query(Player).count(),
        "total_clubs": db.query(Club).count(),
        "total_competitions": db.query(Competition).count(),
        "live_matches": db.query(Match).filter(Match.status == "LIVE").count(),
    }

@app.get("/api/public/clubs")
def public_clubs(db: Session = Depends(get_db)):
    clubs = db.query(Club).order_by(Club.name.asc()).all()
    out = []
    for c in clubs:
        u17 = sum(1 for p in c.players if normalize_category(p.category) == "U17")
        sen = sum(1 for p in c.players if normalize_category(p.category) == "Senior")
        out.append({
            "id": c.id,
            "name": c.name,
            "code": c.code,
            "scope": c.category_scope,
            "location": c.location,
            "founded_year": c.founded_year or "Unverified",
            "history": c.history or "",
            "achievements": c.achievements or "",
            "logo_url": f"/{c.logo_path.lstrip('/')}" if c.logo_path else None,
            "u17_count": u17,
            "senior_count": sen,
        })
    return out

@app.post("/api/admin/clubs")
async def admin_create_club(
    name: str = Form(...),
    code: str = Form(...),
    category_scope: str = Form("Both"),
    founded_year: str = Form("Unverified"),
    history: str = Form(""),
    achievements: str = Form(""),
    logo: Optional[UploadFile] = File(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user, ["Super Administrator", "Registration Administrator"])
    clean_name = name.strip()
    clean_code = code.strip().upper()[:5]
    if not clean_name or len(clean_code) < 2:
        raise HTTPException(status_code=400, detail="Club name and 2-5 letter club code are required.")
    if db.query(Club).filter((Club.name == clean_name) | (Club.code == clean_code)).first():
        raise HTTPException(status_code=400, detail="A club with this name or code already exists.")

    saved_logo = None
    if logo and logo.filename:
        ext = os.path.splitext(logo.filename)[1].lower() or ".png"
        if ext not in [".jpg", ".jpeg", ".png", ".webp"]:
            raise HTTPException(status_code=400, detail="Club logo must be JPG, PNG, or WEBP.")
        dest = f"uploads/clubs/{clean_code}{ext}"
        with open(dest, "wb") as f:
            shutil.copyfileobj(logo.file, f)
        saved_logo = dest

    club = Club(
        name=clean_name,
        code=clean_code,
        category_scope=category_scope,
        location="Aliero, Kebbi State",
        founded_year=(founded_year or "Unverified").strip(),
        history=(history or "").strip(),
        achievements=(achievements or "").strip(),
        logo_path=saved_logo,
    )
    db.add(club)
    db.commit()
    db.refresh(club)
    log_audit(db, user.username, "REGISTER_CLUB", clean_code, f"Added club {clean_name} ({category_scope})")
    return {"id": club.id, "name": club.name, "code": club.code}

@app.get("/api/public/players")
def public_players(
    q: Optional[str] = Query(None),
    club_id: Optional[int] = Query(None),
    category: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    query = db.query(Player)
    if club_id:
        query = query.filter(Player.club_id == club_id)
    if category:
        norm = normalize_category(category)
        if norm == "U17":
            query = query.filter(Player.category.in_(["U17", "U-17"]))
        else:
            query = query.filter(Player.category == "Senior")
    players = query.order_by(Player.id.desc()).all()

    result = []
    for p in players:
        if q:
            ql = q.lower()
            if ql not in p.full_name.lower() and ql not in p.registration_number.lower():
                continue
        eff_status = "EXPIRED" if p.expiry_date < date.today() else p.status
        result.append({
            "id": p.id,
            "reg_number": p.registration_number,
            "full_name": p.full_name,
            "club_name": p.club.name if p.club else "-",
            "position": p.position,
            "category": normalize_category(p.category),
            "age": calc_age(p.date_of_birth),
            "indigene_lga": p.indigene_lga,
            "expiry_date": p.expiry_date.strftime("%d %b %Y"),
            "status": "ACTIVE" if eff_status in ["ACTIVE", "VALID"] else eff_status,
        })
    return result

@app.get("/api/public/verify/{reg_number}")
def verify_player_id(reg_number: str, db: Session = Depends(get_db)):
    p = db.query(Player).filter(Player.registration_number == reg_number.strip().upper()).first()
    if not p:
        raise HTTPException(status_code=404, detail="Player not found")

    eff_status = "EXPIRED" if p.expiry_date < date.today() else p.status
    public_status = "ACTIVE" if eff_status in ["ACTIVE", "VALID"] else eff_status

    return {
        "reg_number": p.registration_number,
        "full_name": p.full_name,
        "photo_url": f"/{p.photo_path.lstrip('/')}" if p.photo_path else None,
        "category": normalize_category(p.category),
        "club_name": p.club.name if p.club else "Unassigned",
        "position": p.position,
        "indigene_lga": p.indigene_lga,
        "status": public_status,
        "expiry_date": p.expiry_date.strftime("%d %b %Y"),
        "issuing_authority": "Aliero Football Association (AFA)",
    }

@app.get("/api/admin/players")
def admin_list_players(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    players = db.query(Player).order_by(Player.id.desc()).all()
    return [
        {
            "id": p.id,
            "reg_number": p.registration_number,
            "full_name": p.full_name,
            "date_of_birth": p.date_of_birth.isoformat(),
            "age": calc_age(p.date_of_birth),
            "club_id": p.club_id,
            "club_name": p.club.name if p.club else "-",
            "position": p.position,
            "category": normalize_category(p.category),
            "indigene_lga": p.indigene_lga,
            "registration_date": p.registration_date.isoformat(),
            "expiry_date": p.expiry_date.strftime("%d %b %Y"),
            "status": "ACTIVE" if p.status in ["ACTIVE", "VALID"] else p.status,
        }
        for p in players
    ]

@app.post("/api/admin/players")
async def admin_register_player(
    full_name: str = Form(...),
    dob: str = Form(...),
    category: str = Form(...),
    club_id: int = Form(...),
    position: str = Form(...),
    indigene_lga: str = Form("Aliero"),
    custom_reg_number: Optional[str] = Form(None),
    photo: Optional[UploadFile] = File(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user, ["Super Administrator", "Registration Administrator"])

    if not full_name.strip():
        raise HTTPException(status_code=400, detail="Player full name is required.")

    try:
        birth_date = date.fromisoformat(dob)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid Date of Birth format.")

    age = calc_age(birth_date)
    norm_cat = normalize_category(category)

    if norm_cat == "U17" and age >= 17:
        raise HTTPException(
            status_code=400,
            detail=f"U17 Age Verification Failed: Player is {age} years old. U17 players must be under 17.",
        )
    if age < 10 or age > 55:
        raise HTTPException(status_code=400, detail=f"Please check Date of Birth (calculated age: {age} years).")

    club = db.query(Club).filter(Club.id == club_id).first()
    if not club:
        raise HTTPException(status_code=404, detail="Selected club does not exist.")

    reg_no = generate_unique_reg_number(db, club.code, custom_reg_number)

    saved_photo = None
    if photo and photo.filename:
        ext = os.path.splitext(photo.filename)[1].lower() or ".jpg"
        if ext not in [".jpg", ".jpeg", ".png", ".webp"]:
            raise HTTPException(status_code=400, detail="Passport photo must be JPG, PNG, or WEBP.")
        dest = f"uploads/players/{reg_no}{ext}"
        with open(dest, "wb") as f:
            shutil.copyfileobj(photo.file, f)
        saved_photo = dest

    issue_dt = date.today()
    exp_dt = add_three_years(issue_dt)

    new_player = Player(
        registration_number=reg_no,
        full_name=full_name.strip(),
        date_of_birth=birth_date,
        club_id=club.id,
        position=position.strip(),
        category=norm_cat,
        indigene_lga=(indigene_lga or "Aliero").strip(),
        photo_path=saved_photo,
        registration_date=issue_dt,
        expiry_date=exp_dt,
        status="ACTIVE",
    )
    db.add(new_player)
    db.commit()
    db.refresh(new_player)

    db.add(PlayerHistory(
        player_id=new_player.id,
        club_name=club.name,
        position=new_player.position,
        season_or_period=f"Registered {issue_dt.strftime('%b %Y')}",
        notes="Initial AFA registration via WorldclassQwallo",
    ))
    db.commit()

    log_audit(db, user.username, "REGISTER_PLAYER", reg_no, f"{new_player.full_name} ({norm_cat}) -> {club.name}")

    return {
        "id": new_player.id,
        "reg_number": new_player.registration_number,
        "full_name": new_player.full_name,
        "expiry_date": exp_dt.strftime("%d %b %Y"),
    }

@app.get("/api/admin/players/{player_id}/card")
def download_afa_player_card(player_id: int, token: str = Query(...), db: Session = Depends(get_db)):
    user = get_user_from_token_str(token, db)
    require_roles(user, ["Super Administrator", "Registration Administrator"])

    p = db.query(Player).filter(Player.id == player_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Player not found")

    card_data = [{
        "registration_number": p.registration_number,
        "full_name": p.full_name,
        "age": calc_age(p.date_of_birth),
        "expiry_date": p.expiry_date.strftime("%d %b %Y"),
        "category": normalize_category(p.category),
        "club_name": p.club.name if p.club else "Unassigned",
        "indigene_lga": p.indigene_lga or "Aliero",
        "position": p.position,
        "photo_path": p.photo_path or "",
    }]

    pdf_buf = build_afa_id_pdf(card_data)
    log_audit(db, user.username, "GENERATE_ID_CARD", p.registration_number, "Downloaded official AFA ID PDF")
    return StreamingResponse(
        pdf_buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="AFA_ID_{p.registration_number}.pdf"'},
    )

# ==================== STAGE 7: COMPETITIONS, FIXTURES, LIVE SCORES & TABLES ====================

@app.get("/api/public/competitions")
def public_competitions(db: Session = Depends(get_db)):
    comps = db.query(Competition).order_by(Competition.id.asc()).all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "season": c.season,
            "format_type": c.format_type,
            "category": c.category,
            "status": c.status,
            "champion": c.champion,
            "description": c.description,
        }
        for c in comps
    ]

@app.post("/api/admin/competitions")
def admin_create_competition(
    name: str = Form(...),
    season: str = Form("2026"),
    format_type: str = Form("League"),
    category: str = Form("Senior"),
    status: str = Form("ONGOING"),
    champion: str = Form(""),
    description: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user, ["Super Administrator", "Competition Administrator"])
    comp = Competition(
        name=name.strip(),
        season=season.strip(),
        format_type=format_type.strip(),
        category=category.strip(),
        status=status.strip().upper(),
        champion=champion.strip(),
        description=description.strip(),
    )
    db.add(comp)
    db.commit()
    db.refresh(comp)
    log_audit(db, user.username, "CREATE_COMPETITION", comp.name, f"{comp.season} ({comp.format_type})")
    return {"id": comp.id, "name": comp.name}

@app.get("/api/public/matches")
def public_matches(
    competition_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    query = db.query(Match)
    if competition_id:
        query = query.filter(Match.competition_id == competition_id)
    if status:
        query = query.filter(Match.status == status.strip().upper())
    matches = query.order_by(Match.id.desc()).all()
    return [
        {
            "id": m.id,
            "competition_id": m.competition_id,
            "competition_name": m.competition.name if m.competition else "-",
            "stage": m.stage,
            "group_name": m.group_name,
            "home_club_id": m.home_club_id,
            "home_club": m.home_club.name if m.home_club else "-",
            "away_club_id": m.away_club_id,
            "away_club": m.away_club.name if m.away_club else "-",
            "match_date": m.match_date,
            "kickoff_time": m.kickoff_time,
            "venue": m.venue,
            "status": m.status,
            "home_score": m.home_score,
            "away_score": m.away_score,
            "goalscorers": m.goalscorers,
            "match_report": m.match_report,
        }
        for m in matches
    ]

@app.post("/api/admin/matches")
def admin_create_match(
    competition_id: int = Form(...),
    stage: str = Form("League Match"),
    group_name: str = Form(""),
    home_club_id: int = Form(...),
    away_club_id: int = Form(...),
    match_date: str = Form(...),
    kickoff_time: str = Form("16:00"),
    venue: str = Form("Aliero Township Stadium"),
    status: str = Form("SCHEDULED"),
    home_score: int = Form(0),
    away_score: int = Form(0),
    goalscorers: str = Form(""),
    match_report: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user, ["Super Administrator", "Competition Administrator"])
    if home_club_id == away_club_id:
        raise HTTPException(status_code=400, detail="Home and Away clubs must be different.")
    m = Match(
        competition_id=competition_id,
        stage=stage.strip(),
        group_name=group_name.strip(),
        home_club_id=home_club_id,
        away_club_id=away_club_id,
        match_date=match_date.strip(),
        kickoff_time=kickoff_time.strip(),
        venue=venue.strip(),
        status=status.strip().upper(),
        home_score=home_score,
        away_score=away_score,
        goalscorers=goalscorers.strip(),
        match_report=match_report.strip(),
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    log_audit(db, user.username, "CREATE_MATCH", f"Match #{m.id}", f"Status: {m.status}")
    return {"id": m.id, "status": m.status}

@app.put("/api/admin/matches/{match_id}")
def admin_update_match(
    match_id: int,
    status: str = Form(...),
    home_score: int = Form(0),
    away_score: int = Form(0),
    goalscorers: str = Form(""),
    match_report: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user, ["Super Administrator", "Competition Administrator"])
    m = db.query(Match).filter(Match.id == match_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Match not found.")
    m.status = status.strip().upper()
    m.home_score = home_score
    m.away_score = away_score
    if goalscorers.strip():
        m.goalscorers = goalscorers.strip()
    if match_report.strip():
        m.match_report = match_report.strip()
    db.commit()
    log_audit(db, user.username, "UPDATE_SCORE", f"Match #{m.id}", f"{m.status}: {m.home_score}-{m.away_score}")
    return {"id": m.id, "status": m.status, "home_score": m.home_score, "away_score": m.away_score}

@app.get("/api/public/standings/{competition_id}")
def competition_standings(competition_id: int, db: Session = Depends(get_db)):
    matches = (
        db.query(Match)
        .filter(
            Match.competition_id == competition_id,
            Match.status == "COMPLETED",
            Match.stage.in_(["League Match", "Group Stage"]),
        )
        .all()
    )
    table = {}

    def ensure_team(club_obj):
        if club_obj.id not in table:
            table[club_obj.id] = {
                "club_id": club_obj.id,
                "club_name": club_obj.name,
                "code": club_obj.code,
                "p": 0, "w": 0, "d": 0, "l": 0,
                "gf": 0, "ga": 0, "gd": 0, "pts": 0,
            }

    for m in matches:
        if not m.home_club or not m.away_club:
            continue
        ensure_team(m.home_club)
        ensure_team(m.away_club)
        h = table[m.home_club.id]
        a = table[m.away_club.id]
        h["p"] += 1
        a["p"] += 1
        h["gf"] += m.home_score
        h["ga"] += m.away_score
        a["gf"] += m.away_score
        a["ga"] += m.home_score
        if m.home_score > m.away_score:
            h["w"] += 1; h["pts"] += 3; a["l"] += 1
        elif m.home_score < m.away_score:
            a["w"] += 1; a["pts"] += 3; h["l"] += 1
        else:
            h["d"] += 1; a["d"] += 1; h["pts"] += 1; a["pts"] += 1

    rows = list(table.values())
    for r in rows:
        r["gd"] = r["gf"] - r["ga"]
    rows.sort(key=lambda x: (x["pts"], x["gd"], x["gf"]), reverse=True)
    return rows

# ==================== STAGE 8: LOCAL NEWS & FOOTBALL ARCHIVES ====================

@app.get("/api/public/news")
def public_news(db: Session = Depends(get_db)):
    posts = db.query(NewsPost).order_by(NewsPost.id.desc()).all()
    return [
        {
            "id": n.id,
            "title": n.title,
            "category": n.category,
            "summary": n.summary,
            "author": n.author,
            "published_at": n.published_at.strftime("%d %b %Y") if n.published_at else "",
        }
        for n in posts
    ]

@app.post("/api/admin/news")
def admin_create_news(
    title: str = Form(...),
    category: str = Form("Competition Update"),
    summary: str = Form(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user, ["Super Administrator", "News/Media Administrator"])
    post = NewsPost(
        title=title.strip(),
        category=category.strip(),
        summary=summary.strip(),
        author=user.full_name,
    )
    db.add(post)
    db.commit()
    log_audit(db, user.username, "PUBLISH_NEWS", post.title[:60], post.category)
    return {"id": post.id, "title": post.title}

@app.get("/api/public/archives")
def public_archives(db: Session = Depends(get_db)):
    items = db.query(ArchiveRecord).order_by(ArchiveRecord.id.desc()).all()
    return [
        {
            "id": a.id,
            "title": a.title,
            "year_or_era": a.year_or_era,
            "category": a.category,
            "verification_status": a.verification_status,
            "details": a.details,
        }
        for a in items
    ]

@app.post("/api/admin/archives")
def admin_create_archive(
    title: str = Form(...),
    year_or_era: str = Form(...),
    category: str = Form("Tournament Winner"),
    verification_status: str = Form("Unverified"),
    details: str = Form(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user, ["Super Administrator", "News/Media Administrator", "Competition Administrator"])
    rec = ArchiveRecord(
        title=title.strip(),
        year_or_era=year_or_era.strip(),
        category=category.strip(),
        verification_status=verification_status.strip(),
        details=details.strip(),
    )
    db.add(rec)
    db.commit()
    log_audit(db, user.username, "ADD_ARCHIVE", rec.title[:60], rec.verification_status)
    return {"id": rec.id, "title": rec.title}

# ==================== STAGE 9: ROLES, SECURITY, AUDIT LOGS & BACKUPS ====================

@app.get("/api/admin/users")
def admin_list_users(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user, ["Super Administrator"])
    users = db.query(User).order_by(User.id.asc()).all()
    return [
        {
            "id": u.id,
            "username": u.username,
            "full_name": u.full_name,
            "role": u.role,
            "is_active": u.is_active,
        }
        for u in users
    ]

@app.post("/api/admin/users")
def admin_create_user(
    username: str = Form(...),
    full_name: str = Form(...),
    password: str = Form(...),
    role: str = Form("Registration Administrator"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user, ["Super Administrator"])
    uname = username.strip()
    if len(uname) < 3 or len(password) < 6:
        raise HTTPException(status_code=400, detail="Username must be at least 3 chars and password at least 6 chars.")
    allowed = [
        "Super Administrator",
        "Registration Administrator",
        "Competition Administrator",
        "News/Media Administrator",
    ]
    if role not in allowed:
        raise HTTPException(status_code=400, detail="Invalid administrator role selected.")
    if db.query(User).filter(User.username == uname).first():
        raise HTTPException(status_code=400, detail="An administrator with this username already exists.")

    new_u = User(
        username=uname,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        role=role,
        is_active=1,
    )
    db.add(new_u)
    db.commit()
    log_audit(db, user.username, "CREATE_ADMIN", uname, f"Assigned role: {role}")
    return {"id": new_u.id, "username": new_u.username, "role": new_u.role}

@app.post("/api/admin/change-password")
def admin_change_password(
    current_password: str = Form(...),
    new_password: str = Form(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if len(new_password.strip()) < 6:
        raise HTTPException(status_code=400, detail="New password must be at least 6 characters.")
    user.password_hash = hash_password(new_password.strip())
    db.commit()
    log_audit(db, user.username, "CHANGE_PASSWORD", user.username, "Updated account password")
    return {"message": "Password updated successfully."}

@app.get("/api/admin/audit-logs")
def admin_audit_logs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user, ["Super Administrator"])
    logs = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(100).all()
    return [
        {
            "id": l.id,
            "actor": l.actor,
            "action": l.action,
            "target": l.target,
            "details": l.details or "",
            "timestamp": l.timestamp.strftime("%Y-%m-%d %H:%M UTC") if l.timestamp else "",
        }
        for l in logs
    ]

@app.get("/api/admin/backup/json")
def admin_export_backup(token: str = Query(...), db: Session = Depends(get_db)):
    user = get_user_from_token_str(token, db)
    require_roles(user, ["Super Administrator"])

    payload = {
        "exported_at": datetime.utcnow().isoformat() + "Z",
        "platform": "WorldclassQwallo (Aliero Football Association Registry)",
        "clubs": [
            {
                "id": c.id, "name": c.name, "code": c.code, "category_scope": c.category_scope,
                "founded_year": c.founded_year, "history": c.history, "achievements": c.achievements,
            }
            for c in db.query(Club).all()
        ],
        "players": [
            {
                "id": p.id, "registration_number": p.registration_number, "full_name": p.full_name,
                "date_of_birth": p.date_of_birth.isoformat(), "club_id": p.club_id,
                "position": p.position, "category": p.category, "indigene_lga": p.indigene_lga,
                "registration_date": p.registration_date.isoformat(), "expiry_date": p.expiry_date.isoformat(),
                "status": p.status,
            }
            for p in db.query(Player).all()
        ],
        "competitions": [
            {
                "id": comp.id, "name": comp.name, "season": comp.season,
                "format_type": comp.format_type, "category": comp.category, "status": comp.status,
            }
            for comp in db.query(Competition).all()
        ],
        "matches": [
            {
                "id": m.id, "competition_id": m.competition_id, "stage": m.stage,
                "home_club_id": m.home_club_id, "away_club_id": m.away_club_id,
                "match_date": m.match_date, "status": m.status,
                "home_score": m.home_score, "away_score": m.away_score, "goalscorers": m.goalscorers,
            }
            for m in db.query(Match).all()
        ],
        "news": [
            {"id": n.id, "title": n.title, "category": n.category, "summary": n.summary}
            for n in db.query(NewsPost).all()
        ],
        "archives": [
            {
                "id": a.id, "title": a.title, "year_or_era": a.year_or_era,
                "verification_status": a.verification_status, "details": a.details,
            }
            for a in db.query(ArchiveRecord).all()
        ],
    }
    log_audit(db, user.username, "EXPORT_BACKUP", "FULL_JSON", f"Exported {len(payload['players'])} players & {len(payload['clubs'])} clubs")
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": f'attachment; filename="WorldclassQwallo_Backup_{date.today().isoformat()}.json"'},
    )
from fastapi.responses import Response

@app.get("/robots.txt", include_in_schema=False)
def robots_txt():
    content = (
        "User-agent: *\n"
        "Allow: /\n"
        "Sitemap: https://onrender.com"
    )
    return Response(content=content, media_type="text/plain")

@app.get("/sitemap.xml", include_in_schema=False)
def sitemap_xml():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://sitemaps.org">
  <url>
    <loc>https://onrender.com</loc>
    <lastmod>2026-12-15</lastmod>
    <changefreq>daily</changefreq>
    <priority>1.0</priority>
  </url>
</urlset>"""
    return Response(content=xml, media_type="application/xml")
    
