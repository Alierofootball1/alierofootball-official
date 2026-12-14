import os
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
from fastapi.responses import StreamingResponse, FileResponse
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
    comp_format = Column(String(40), default="League")  # League, Group + Knockout, Knockout
    category = Column(String(20), default="Senior")
    is_flagship = Column(Integer, default=0)
    description = Column(Text, default="")
    champion = Column(String(120), default="Ongoing / TBD")

class MatchFixture(Base):
    __tablename__ = "matches"
    id = Column(Integer, primary_key=True, index=True)
    competition_id = Column(Integer, ForeignKey("competitions.id"), nullable=False)
    stage = Column(String(60), default="Matchday 1")  # Matchday 1, Group A, Quarter-final, Semi-final, Third-place, Final
    match_date = Column(String(30), nullable=False)
    kickoff_time = Column(String(20), default="16:00")
    venue = Column(String(100), default="Aliero Township Stadium")
    home_club_id = Column(Integer, ForeignKey("clubs.id"), nullable=False)
    away_club_id = Column(Integer, ForeignKey("clubs.id"), nullable=False)
    home_score = Column(Integer, default=0)
    away_score = Column(Integer, default=0)
    status = Column(String(20), default="SCHEDULED")  # SCHEDULED, LIVE, COMPLETED
    goalscorers = Column(Text, default="")
    match_report = Column(Text, default="")

class NewsArticle(Base):
    __tablename__ = "news_articles"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    category = Column(String(50), default="Competition Update")
    summary = Column(Text, nullable=False)
    author = Column(String(80), default="WorldclassQwallo Desk")
    published_at = Column(DateTime, default=datetime.utcnow)

class ArchiveRecord(Base):
    __tablename__ = "archive_records"
    id = Column(Integer, primary_key=True, index=True)
    year_or_era = Column(String(40), nullable=False)
    title = Column(String(180), nullable=False)
    competition_or_club = Column(String(120), default="Aliero Football")
    details = Column(Text, nullable=False)
    verification_status = Column(String(30), default="Verified")  # Verified or Unverified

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
    return "U17" if c == "U17" else "Senior"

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
                ("Aliero Premier League", "2026", "League", "Senior", 1, "Flagship annual league competition for Aliero football clubs."),
                ("Aliero Champions League", "2026", "Group + Knockout", "Senior", 0, "Premier cup tournament featuring group stages and knockout rounds."),
                ("Ramadan Cup", "2026", "Knockout", "Both", 0, "Annual Ramadan grassroots football tournament across Aliero."),
                ("Maraqi Competition (Babbar Sallah)", "2026", "Knockout", "Both", 0, "Traditional Babbar Sallah festival tournament in Aliero."),
            ]
            for name, season, fmt, cat, flag, desc in comps:
                db.add(Competition(name=name, season=season, comp_format=fmt, category=cat, is_flagship=flag, description=desc))
            db.commit()

        if db.query(NewsArticle).count() == 0:
            db.add(NewsArticle(
                title="WorldclassQwallo Digital Football Records System Launches in Aliero",
                category="Platform Announcement",
                summary="WorldclassQwallo has launched official digital player documentation, club archiving, competition tracking, and AFA ID verification for Aliero, Kebbi State.",
                author="WorldclassQwallo Editorial Desk",
            ))
            db.commit()

seed_initial_data()

app = FastAPI(title="WorldclassQwallo — Aliero Grassroots Football Platform")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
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
        raise HTTPException(status_code=401, detail="Unauthorized PDF access")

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
    return {"access_token": token, "token_type": "bearer", "username": user.username, "full_name": user.full_name, "role": user.role}

@app.get("/api/public/summary")
def public_summary(db: Session = Depends(get_db)):
    return {
        "total_players": db.query(Player).count(),
        "total_clubs": db.query(Club).count(),
        "total_competitions": db.query(Competition).count(),
        "live_matches": db.query(MatchFixture).filter(MatchFixture.status == "LIVE").count(),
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
def public_players(q: Optional[str] = Query(None), club_id: Optional[int] = Query(None), category: Optional[str] = Query(None), db: Session = Depends(get_db)):
    query = db.query(Player)
    if club_id:
        query = query.filter(Player.club_id == club_id)
    if category:
        norm = normalize_category(category)
        query = query.filter(Player.category.in_(["U17", "U-17"])) if norm == "U17" else query.filter(Player.category == "Senior")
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
        raise HTTPException(status_code=400, detail=f"U17 Age Verification Failed: Player is {age} years old. U17 players must be under 17.")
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
    return {"id": new_player.id, "reg_number": new_player.registration_number, "full_name": new_player.full_name, "expiry_date": exp_dt.strftime("%d %b %Y")}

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
    return StreamingResponse(pdf_buf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="AFA_ID_{p.registration_number}.pdf"'})

# ================= STAGE 7: COMPETITIONS, FIXTURES, LIVE SCORES & STANDINGS =================

@app.get("/api/public/competitions")
def public_competitions(db: Session = Depends(get_db)):
    comps = db.query(Competition).order_by(Competition.is_flagship.desc(), Competition.id.asc()).all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "season": c.season,
            "comp_format": c.comp_format,
            "category": c.category,
            "is_flagship": bool(c.is_flagship),
            "description": c.description,
            "champion": c.champion,
        }
        for c in comps
    ]

@app.post("/api/admin/competitions")
def admin_create_competition(
    name: str = Form(...),
    season: str = Form("2026"),
    comp_format: str = Form("League"),
    category: str = Form("Senior"),
    description: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user, ["Super Administrator", "Competition Administrator"])
    comp = Competition(name=name.strip(), season=season.strip(), comp_format=comp_format.strip(), category=category.strip(), description=description.strip())
    db.add(comp)
    db.commit()
    db.refresh(comp)
    log_audit(db, user.username, "CREATE_COMPETITION", comp.name, f"{comp.season} ({comp.comp_format})")
    return {"id": comp.id, "name": comp.name}

@app.get("/api/public/matches")
def public_matches(competition_id: Optional[int] = Query(None), status: Optional[str] = Query(None), db: Session = Depends(get_db)):
    q = db.query(MatchFixture)
    if competition_id:
        q = q.filter(MatchFixture.competition_id == competition_id)
    if status:
        q = q.filter(MatchFixture.status == status.upper())
    matches = q.order_by(MatchFixture.id.desc()).all()
    club_map = {c.id: c.name for c in db.query(Club).all()}
    comp_map = {c.id: c.name for c in db.query(Competition).all()}
    return [
        {
            "id": m.id,
            "competition_id": m.competition_id,
            "competition_name": comp_map.get(m.competition_id, "Competition"),
            "stage": m.stage,
            "match_date": m.match_date,
            "kickoff_time": m.kickoff_time,
            "venue": m.venue,
            "home_club_id": m.home_club_id,
            "home_club": club_map.get(m.home_club_id, "Home"),
            "away_club_id": m.away_club_id,
            "away_club": club_map.get(m.away_club_id, "Away"),
            "home_score": m.home_score,
            "away_score": m.away_score,
            "status": m.status,
            "goalscorers": m.goalscorers or "",
            "match_report": m.match_report or "",
        }
        for m in matches
    ]

@app.post("/api/admin/matches")
def admin_create_match(
    competition_id: int = Form(...),
    stage: str = Form("Matchday 1"),
    match_date: str = Form(...),
    kickoff_time: str = Form("16:00"),
    venue: str = Form("Aliero Township Stadium"),
    home_club_id: int = Form(...),
    away_club_id: int = Form(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user, ["Super Administrator", "Competition Administrator"])
    if home_club_id == away_club_id:
        raise HTTPException(status_code=400, detail="Home club and Away club cannot be the same.")
    m = MatchFixture(
        competition_id=competition_id,
        stage=stage.strip(),
        match_date=match_date.strip(),
        kickoff_time=kickoff_time.strip(),
        venue=venue.strip(),
        home_club_id=home_club_id,
        away_club_id=away_club_id,
        status="SCHEDULED",
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    log_audit(db, user.username, "CREATE_FIXTURE", f"Match #{m.id}", f"Comp {competition_id} | {stage}")
    return {"id": m.id, "message": "Fixture scheduled"}

@app.post("/api/admin/matches/{match_id}/score")
def admin_update_match_score(
    match_id: int,
    home_score: int = Form(...),
    away_score: int = Form(...),
    status: str = Form(...),
    goalscorers: str = Form(""),
    match_report: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user, ["Super Administrator", "Competition Administrator"])
    m = db.query(MatchFixture).filter(MatchFixture.id == match_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Match not found")
    norm_status = status.strip().upper()
    if norm_status not in ["SCHEDULED", "LIVE", "COMPLETED"]:
        raise HTTPException(status_code=400, detail="Status must be SCHEDULED, LIVE, or COMPLETED.")
    m.home_score = max(0, home_score)
    m.away_score = max(0, away_score)
    m.status = norm_status
    m.goalscorers = goalscorers.strip()
    m.match_report = match_report.strip()
    db.commit()
    log_audit(db, user.username, "UPDATE_MATCH_SCORE", f"Match #{m.id}", f"{m.home_score}-{m.away_score} ({m.status})")
    return {"id": m.id, "status": m.status, "score": f"{m.home_score} - {m.away_score}"}

@app.get("/api/public/standings/{competition_id}")
def public_standings(competition_id: int, db: Session = Depends(get_db)):
    matches = db.query(MatchFixture).filter(
        MatchFixture.competition_id == competition_id,
        MatchFixture.status == "COMPLETED",
    ).all()
    clubs = {c.id: c for c in db.query(Club).all()}
    table = {}

    def ensure_row(cid: int):
        if cid not in table:
            c = clubs.get(cid)
            table[cid] = {
                "club_id": cid,
                "club_name": c.name if c else f"Club #{cid}",
                "code": c.code if c else "---",
                "played": 0, "won": 0, "drawn": 0, "lost": 0,
                "gf": 0, "ga": 0, "gd": 0, "pts": 0,
            }

    for m in matches:
        ensure_row(m.home_club_id)
        ensure_row(m.away_club_id)
        h, a = table[m.home_club_id], table[m.away_club_id]
        h["played"] += 1; a["played"] += 1
        h["gf"] += m.home_score; h["ga"] += m.away_score
        a["gf"] += m.away_score; a["ga"] += m.home_score
        if m.home_score > m.away_score:
            h["won"] += 1; h["pts"] += 3; a["lost"] += 1
        elif m.away_score > m.home_score:
            a["won"] += 1; a["pts"] += 3; h["lost"] += 1
        else:
            h["drawn"] += 1; a["drawn"] += 1; h["pts"] += 1; a["pts"] += 1

    for row in table.values():
        row["gd"] = row["gf"] - row["ga"]

    sorted_rows = sorted(table.values(), key=lambda r: (r["pts"], r["gd"], r["gf"]), reverse=True)
    for idx, r in enumerate(sorted_rows, start=1):
        r["pos"] = idx
    return sorted_rows

# ================= STAGE 8: LOCAL FOOTBALL NEWS & HISTORICAL ARCHIVES =================

@app.get("/api/public/news")
def public_news(db: Session = Depends(get_db)):
    items = db.query(NewsArticle).order_by(NewsArticle.id.desc()).all()
    return [
        {
            "id": n.id,
            "title": n.title,
            "category": n.category,
            "summary": n.summary,
            "author": n.author,
            "published_at": n.published_at.strftime("%d %b %Y"),
        }
        for n in items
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
    n = NewsArticle(title=title.strip(), category=category.strip(), summary=summary.strip(), author=user.full_name)
    db.add(n)
    db.commit()
    log_audit(db, user.username, "PUBLISH_NEWS", n.title, n.category)
    return {"id": n.id, "title": n.title}

@app.get("/api/public/archives")
def public_archives(db: Session = Depends(get_db)):
    items = db.query(ArchiveRecord).order_by(ArchiveRecord.year_or_era.desc(), ArchiveRecord.id.desc()).all()
    return [
        {
            "id": a.id,
            "year_or_era": a.year_or_era,
            "title": a.title,
            "competition_or_club": a.competition_or_club,
            "details": a.details,
            "verification_status": a.verification_status,
        }
        for a in items
    ]

@app.post("/api/admin/archives")
def admin_create_archive(
    year_or_era: str = Form(...),
    title: str = Form(...),
    competition_or_club: str = Form("Aliero Football"),
    details: str = Form(...),
    verification_status: str = Form("Verified"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user, ["Super Administrator", "News/Media Administrator", "Competition Administrator"])
    rec = ArchiveRecord(
        year_or_era=year_or_era.strip(),
        title=title.strip(),
        competition_or_club=competition_or_club.strip(),
        details=details.strip(),
        verification_status=verification_status.strip(),
    )
    db.add(rec)
    db.commit()
    log_audit(db, user.username, "ADD_ARCHIVE", rec.title, f"{rec.year_or_era} ({rec.verification_status})")
    return {"id": rec.id, "title": rec.title}
