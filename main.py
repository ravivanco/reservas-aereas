# main.py
import os
import datetime
from typing import Optional

import pyodbc
import httpx
import jwt
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Depends, APIRouter
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr
from passlib.context import CryptContext

# ------------------------ Config (.env) ------------------------
load_dotenv()

SQL_SERVER   = os.getenv("SQL_SERVER", "127.0.0.1")
SQL_PORT     = os.getenv("SQL_PORT", "1433")
SQL_DB       = os.getenv("SQL_DB", "air_tickets")
SQL_USER     = os.getenv("SQL_USER", "app_user")
SQL_PASSWORD = os.getenv("SQL_PASSWORD", "C0ntra$eñaS3gura!")

JWT_SECRET     = os.getenv("JWT_SECRET", "change_me")
JWT_EXP_HOURS  = int(os.getenv("JWT_EXP_HOURS", "12"))

AMADEUS_BASE   = os.getenv("AMADEUS_BASE", "https://test.api.amadeus.com")
AMADEUS_KEY    = os.getenv("AMADEUS_KEY", "")
AMADEUS_SECRET = os.getenv("AMADEUS_SECRET", "")

ODBC_DRIVER = os.getenv("ODBC_DRIVER", "ODBC Driver 18 for SQL Server")

CONN_STR = (
    f"DRIVER={{{ODBC_DRIVER}}};"
    f"SERVER={SQL_SERVER},{SQL_PORT};"
    f"DATABASE={SQL_DB};"
    f"UID={SQL_USER};PWD={SQL_PASSWORD};"
    "TrustServerCertificate=yes;"
)

# ------------------------ App base ------------------------
app = FastAPI(title="Reserva Tickets Aéreos - SOA")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)

# API router con prefijo /api
api = APIRouter()

# Seguridad
pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()

def hash_pw(p: str) -> str: return pwd.hash(p)
def verify_pw(p: str, h: str) -> bool: return pwd.verify(p, h)

def make_jwt(user_id: int) -> str:
    payload = {
        "sub": user_id,
        "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=JWT_EXP_HOURS),
        "iat": datetime.datetime.utcnow(),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")

def current_uid(token: HTTPAuthorizationCredentials = Depends(security)) -> int:
    try:
        data = jwt.decode(
            token.credentials, JWT_SECRET, algorithms=["HS256"],
            options={"require_exp": True}, leeway=60
        )
        return int(data["sub"])
    except Exception:
        raise HTTPException(401, "Token inválido")

# DB
def get_conn():
    try:
        return pyodbc.connect(CONN_STR, autocommit=False)
    except Exception as e:
        raise HTTPException(500, f"DB connection error: {e}")

# ------------------------ Modelos ------------------------
class RegisterIn(BaseModel):
    email: EmailStr
    password: str

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class BookingIn(BaseModel):
    offer_id: str
    origin: str
    destination: str
    departure_date: str
    return_date: Optional[str] = None
    total_amount: float
    currency: str = "USD"

# ------------------------ Auth ------------------------
@api.post("/auth/register")
def register(body: RegisterIn):
    conn = get_conn()
    try:
        cur = conn.cursor()
        if cur.execute("SELECT 1 FROM users WHERE email = ?", body.email).fetchone():
            raise HTTPException(400, "El email ya está registrado")
        cur.execute(
            "INSERT INTO users(email, password_hash) VALUES(?,?)",
            (body.email, hash_pw(body.password))
        )
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()

@api.post("/auth/login")
def login(body: LoginIn):
    conn = get_conn()
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT id, password_hash FROM users WHERE email = ?", body.email
        ).fetchone()
        if not row or not verify_pw(body.password, row[1]):
            raise HTTPException(401, "Credenciales inválidas")
        token = make_jwt(row[0])
        return {"access_token": token, "token_type": "bearer"}
    finally:
        conn.close()

# ------------------------ Amadeus ------------------------
async def amadeus_token() -> str:
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(
            f"{AMADEUS_BASE}/v1/security/oauth2/token",
            data={
                "grant_type": "client_credentials",
                "client_id": AMADEUS_KEY,
                "client_secret": AMADEUS_SECRET,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if r.status_code >= 400:
            raise HTTPException(502, f"Amadeus auth error: {r.text}")
        return r.json()["access_token"]

@api.get("/flights/search")
async def flights_search(origin: str, destination: str, date: str, adults: int = 1):
    token = await amadeus_token()
    params = {
        "originLocationCode": origin.upper(),
        "destinationLocationCode": destination.upper(),
        "departureDate": date,
        "adults": adults,
        "currencyCode": "USD",
        "max": 10,
    }
    async with httpx.AsyncClient(timeout=40) as c:
        r = await c.get(
            f"{AMADEUS_BASE}/v2/shopping/flight-offers",
            params=params,
            headers={"Authorization": f"Bearer {token}"},
        )
        if r.status_code >= 400:
            try:
                detail = r.json()
            except Exception:
                detail = r.text
            raise HTTPException(502, f"Amadeus search error: {detail}")
        return r.json()

# ------------------------ Reservas ------------------------
@api.post("/bookings")
def create_booking(b: BookingIn, user_id: int = Depends(current_uid)):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO bookings
              (user_id, offer_id, origin, destination, departure_date, return_date, total_amount, currency)
            VALUES (?,?,?,?,?,?,?,?)
            """,
            (
                user_id, b.offer_id, b.origin, b.destination,
                b.departure_date, b.return_date, b.total_amount, b.currency
            ),
        )
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()

@api.get("/bookings")
def list_bookings(user_id: int = Depends(current_uid)):
    conn = get_conn()
    try:
        cur = conn.cursor()
        rows = cur.execute(
            """
            SELECT id, offer_id, origin, destination, departure_date, return_date,
                   total_amount, currency, created_at
            FROM bookings
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user_id,),
        ).fetchall()
        data = []
        for r in rows:
            data.append({
                "id": r[0], "offer_id": r[1], "origin": r[2], "destination": r[3],
                "departure_date": str(r[4]),
                "return_date": (str(r[5]) if r[5] else None),
                "total_amount": float(r[6]), "currency": r[7],
                "created_at": str(r[8]),
            })
        return {"items": data}
    finally:
        conn.close()

# ------------------------ Health ------------------------
@api.get("/health")
def health():
    return {"status": "ok"}

# ---- Montajes finales ----
# API en /api/*
app.include_router(api, prefix="/api")

# Frontend (HTML/JS/CSS) en raíz /
if os.path.isdir("frontend"):
    app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
