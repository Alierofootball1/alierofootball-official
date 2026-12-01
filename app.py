from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse, PlainTextResponse, FileResponse, Response
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy.orm import Session
from pdf_cards import (
    SessionLocal, get_db, User, Club, Player, Payment, AuditLog,
    SECRET_KEY, pwd_context, calc_age, get_current_user,
    PUBLIC_SITE_URL, build_pdf
)
import io, csv, json, shutil, jwt
from datetime import datetime, date, timedelta
from typing import Optional, List

app = FastAPI(title="Alierofootball Official Registry")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def home():
    return FileResponse("static/index.html")

@app.get("/robots.txt", response_class=PlainTextResponse)
def robots():
    return f"User-agent: *\nAllow: /\nDisallow: /api/\nSitemap: {PUBLIC_SITE_URL}/sitemap.xml\n"

@app.get("/sitemap.xml")
def sitemap():
    return Response(content=f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://sitemaps.org"><url><loc>{PUBLIC_SITE_URL}/</loc></url></urlset>', media_type="application/xml")

@app.post("/api/auth/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == form.username, User.is_active == 1).first()
    if not user or not pwd_context.verify(form.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    token = jwt.encode({"sub": user.username, "exp": datetime.utcnow() + timedelta(hours=12)}, SECRET_KEY, algorithm="HS256")
    return {"access_token": token, "user": {"username": user.username, "full_name": user.full_name, "role": user.role, "club_id": user.club_id}}

class CredUpdate(BaseModel):
    full_name: Optional[str] = None
    new_username: Optional[str] = None
    new_password: Optional[str] = None

@app.post("/api/founder/settings/credentials")
def update_creds(p: CredUpdate, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    if u.role != "Super Administrator":
        raise HTTPException(status_code=403, detail="Founder access only")
    if p.new_username:
        u.username = p.new_username.strip()
    if p.full_name:
        u.full_name = p.full_name.strip()
    if p.new_password:
        u.password_hash = pwd_context.hash(p.new_password)
    db.commit()
    return {"message": "Founder credentials updated! Please sign in again."}

class StaffCreate(BaseModel):
    full_name: str
    username: str
    password: str
    role: str
    club_id: Optional[int] = None

@app.post("/api/auth/users")
def create_staff(p: StaffCreate, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    if u.role not in ["Super Administrator", "AFA Administrator"]:
        raise HTTPException(status_code=403, detail="Not permitted")
    if db.query(User).filter(User.username == p.username.strip()).first():
        raise HTTPException(status_code=400, detail="Username already exists")
    db.add(User(full_name=p.full_name.strip(), username=p.username.strip(), password_hash=pwd_context.hash(p.password), role=p.role, club_id=p.club_id))
    db.commit()
    return {"message": "Staff account created", "username": p.username}

@app.get("/api/founder/backup")
def download_full_backup(db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    if u.role != "Super Administrator":
        raise HTTPException(status_code=403, detail="Founder access only")
    data = {
        "exported_at": str(datetime.utcnow()),
        "clubs": [{"id": c.id, "name": c.name, "code": c.code, "scope": c.category_scope} for c in db.query(Club).all()],
        "players": [
            {
                "reg": p.registration_number, "name": p.full_name, "dob": str(p.date_of_birth),
                "club": p.club.name, "pos": p.position, "cat": p.category, "phone": p.phone_number,
                "status": p.status, "expiry": str(p.expiry_date),
                "paid": p.payment.status if p.payment else "UNPAID"
            }
            for p in db.query(Player).all()
        ]
    }
    return Response(content=json.dumps(data, indent=2), media_type="application/json", headers={"Content-Disposition": "attachment; filename=alierofootball_full_backup.json"})

@app.get("/api/dashboard/stats")
def stats(db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    q = db.query(Player)
    if u.role == "Club Administrator" and u.club_id:
        q = q.filter(Player.club_id == u.club_id)
    players = q.all()
    paid = [p for p in players if p.payment and p.payment.status == "PAID"]
    return {
        "total_registered_players": len(players),
        "total_u17_players": sum(1 for p in players if p.category == "U-17"),
        "total_senior_players": sum(1 for p in players if p.category == "Senior"),
        "total_revenue_ngn": len(paid) * 500
    }

class ClubIn(BaseModel):
    name: str
    code: str
    category_scope: str = "Both"

@app.get("/api/clubs")
def get_clubs(db: Session = Depends(get_db)):
    return [
        {
            "id": c.id, "name": c.name, "code": c.code, "category_scope": c.category_scope, "location": c.location,
            "u17_count": sum(1 for p in c.players if p.category == "U-17"),
            "senior_count": sum(1 for p in c.players if p.category == "Senior"),
            "total_players": len(c.players)
        }
        for c in db.query(Club).order_by(Club.name).all()
    ]

@app.post("/api/clubs")
def add_club(c: ClubIn, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    code = c.code.strip().upper()
    if not code.isalnum() or len(code) != 3:
        raise HTTPException(status_code=400, detail="Club code must be 3 letters/numbers (e.g. APR, SCO, 11S)")
    if db.query(Club).filter((Club.name == c.name.strip()) | (Club.code == code)).first():
        raise HTTPException(status_code=400, detail="Club name or code already exists")
    club = Club(name=c.name.strip(), code=code, category_scope=c.category_scope)
    db.add(club); db.commit()
    return {"id": club.id, "name": club.name, "code": club.code}

class PlayerIn(BaseModel):
    full_name: str
    date_of_birth: date
    club_id: int
    position: str
    category: str
    phone_number: str
    years_of_experience: int = 0
    preferred_foot: str = "Right"
    payment_paid: bool = False
    payment_reference: Optional[str] = None

@app.get("/api/players")
def get_players(q: Optional[str] = None, club_id: Optional[int] = None, category: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(Player)
    if club_id: query = query.filter(Player.club_id == club_id)
    if category: query = query.filter(Player.category == category)
    if q:
        t = f"%{q.strip()}%"
        query = query.filter((Player.full_name.ilike(t)) | (Player.registration_number.ilike(t)))
    return [
        {
            "id": p.id, "registration_number": p.registration_number, "full_name": p.full_name,
            "age": calc_age(p.date_of_birth), "date_of_birth": str(p.date_of_birth),
            "club_id": p.club_id, "club_name": p.club.name, "club_code": p.club.code,
            "position": p.position, "category": p.category, "status": p.status,
            "expiry_date": str(p.expiry_date), "photo_url": p.photo_path,
            "payment_status": p.payment.status if p.payment else "UNPAID"
        }
        for p in query.order_by(Player.id.desc()).all()
    ]

@app.post("/api/players")
def create_player(p: PlayerIn, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    club = db.query(Club).filter(Club.id == p.club_id).first()
    if not club: raise HTTPException(status_code=404, detail="Club not found")
    age = calc_age(p.date_of_birth)
    if p.category == "U-17" and age > 18 and u.role != "Super Administrator":
        raise HTTPException(status_code=422, detail=f"Blocked: Player is {age} yrs old. U-17 is limited to 18 and under.")
    last = db.query(Player).order_by(Player.id.desc()).first()
    seq = (last.id + 1) if last else 1
    while db.query(Player).filter(Player.registration_number == f"AFA{seq:03d}{club.code}").first():
        seq += 1
    reg = f"AFA{seq:03d}{club.code}"
    player = Player(
        registration_number=reg, full_name=p.full_name.strip(), date_of_birth=p.date_of_birth,
        club_id=club.id, position=p.position.upper(), category=p.category,
        phone_number=p.phone_number.strip(), years_of_experience=p.years_of_experience,
        preferred_foot=p.preferred_foot, expiry_date=date.today() + timedelta(days=365)
    )
    db.add(player); db.flush()
    db.add(Payment(
        player_id=player.id, amount_ngn=500.0,
        status="PAID" if (p.payment_paid and p.payment_reference) else "UNPAID",
        payment_reference=p.payment_reference, payment_date=datetime.utcnow() if p.payment_paid else None,
        recorded_by=u.username
    ))
    db.commit()
    return {"registration_number": reg, "full_name": player.full_name}

@app.post("/api/players/{reg}/photo")
def upload_photo(reg: str, file: UploadFile = File(...), db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    player = db.query(Player).filter(Player.registration_number == reg.upper()).first()
    if not player: raise HTTPException(status_code=404, detail="Player not found")
    ext = file.filename.split(".")[-1].lower()
    dest = f"uploads/players/{player.registration_number}.{ext}"
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    player.photo_path = f"/{dest}"
    db.commit()
