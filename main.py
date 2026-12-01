from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import hashlib
import hmac
import joblib
import os
import secrets
import sqlite3

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def init_db():
    conn = sqlite3.connect("sentiment.db")
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            email TEXT PRIMARY KEY,
            password TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT,
            category TEXT,
            text TEXT,
            sentiment TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS admin_accounts (
            email TEXT PRIMARY KEY COLLATE NOCASE,
            username TEXT NOT NULL,
            password_hash TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()

init_db()

model_path = "sentiment_model.pkl"
vectorizer_path = "vectorizer.pkl"

if os.path.exists(model_path) and os.path.exists(vectorizer_path):
    model = joblib.load(model_path)
    vectorizer = joblib.load(vectorizer_path)
else:
    model = None
    vectorizer = None

class AuthRequest(BaseModel):
    email: str
    password: str

class AdminAuthRequest(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)

class AdminRegistrationRequest(AdminAuthRequest):
    username: str = Field(min_length=1, max_length=100)
    bootstrap_token: str = Field(default="", max_length=512)

class AnalysisRequest(BaseModel):
    email: str
    category: str
    text: str

@app.post("/register")
def register(req: AuthRequest):
    conn = sqlite3.connect("sentiment.db")
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO users (email, password) VALUES (?, ?)", (req.email, req.password))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=400, detail="ይህ ኢሜይል አስቀድሞ ተመዝግቧል")
    conn.close()
    return {"message": "Successfully registered", "email": req.email}
@app.post("/login")
def login(req: AuthRequest):
    conn = sqlite3.connect("sentiment.db")
    cursor = conn.cursor()
    cursor.execute("SELECT password FROM users WHERE email = ?", (req.email,))
    row = cursor.fetchone()
    conn.close()
    
    if not row or row[0] != req.password:
        raise HTTPException(status_code=400, detail="Invalid email or password")
    return {"message": "Login successful", "email": req.email}

def hash_admin_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    password_hash = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=2**14,
        r=8,
        p=1,
        dklen=32,
    )
    return f"scrypt${salt.hex()}${password_hash.hex()}"

def verify_admin_password(password: str, password_hash: str) -> bool:
    try:
        algorithm, salt_hex, expected_hash_hex = password_hash.split("$")
        if algorithm != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected_hash = bytes.fromhex(expected_hash_hex)
    except ValueError:
        return False

    actual_hash = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=2**14,
        r=8,
        p=1,
        dklen=len(expected_hash),
    )
    return hmac.compare_digest(actual_hash, expected_hash)

@app.post("/admin/register", status_code=201)
def admin_register(req: AdminRegistrationRequest):
    configured_bootstrap_token = os.getenv("ADMIN_BOOTSTRAP_TOKEN", "").strip()
    provided_bootstrap_token = (req.bootstrap_token or "").strip()

    if configured_bootstrap_token and not hmac.compare_digest(
        provided_bootstrap_token.encode("utf-8"),
        configured_bootstrap_token.encode("utf-8"),
    ):
        raise HTTPException(status_code=401, detail="Invalid admin setup token")

    email = req.email.strip().casefold()
    username = req.username.strip()
    if not email or not username:
        raise HTTPException(status_code=422, detail="Username and email are required")
    if len(req.password) < 1:
        raise HTTPException(status_code=422, detail="Admin password is required")

    conn = sqlite3.connect("sentiment.db")
    cursor = conn.cursor()
    try:
        conn.execute("BEGIN IMMEDIATE")
        cursor.execute("SELECT COUNT(*) FROM admin_accounts")
        admin_count = cursor.fetchone()[0]
        if admin_count:
            cursor.execute(
                "SELECT email, username, password_hash FROM admin_accounts"
            )
            accounts = cursor.fetchall()
            is_demo_account = (
                admin_count == 1
                and accounts[0][0] == "admin@localhost"
                and accounts[0][1] == "Admin"
                and verify_admin_password("Admin@123456", accounts[0][2])
            )
            if not is_demo_account:
                raise HTTPException(status_code=409, detail="Admin setup is already complete")
            cursor.execute("DELETE FROM admin_accounts WHERE email = ?", (accounts[0][0],))
        cursor.execute(
            "INSERT INTO admin_accounts (email, username, password_hash) VALUES (?, ?, ?)",
            (email, username, hash_admin_password(req.password)),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="An admin account with this email already exists")
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {"message": "Admin account created", "email": email}

@app.post("/admin/login")
def admin_login(req: AdminAuthRequest):
    email = req.email.strip().casefold()
    conn = sqlite3.connect("sentiment.db")
    cursor = conn.cursor()
    cursor.execute("SELECT password_hash FROM admin_accounts WHERE email = ?", (email,))
    row = cursor.fetchone()
    conn.close()

    if row and verify_admin_password(req.password, row[0]):
        return {"message": "Admin login successful", "email": email}

    admin_email = os.getenv("ADMIN_EMAIL")
    admin_password = os.getenv("ADMIN_PASSWORD")
    if admin_email and admin_password:
        admin_email = admin_email.strip().casefold()
        email_matches = hmac.compare_digest(email.encode("utf-8"), admin_email.encode("utf-8"))
        password_matches = hmac.compare_digest(req.password.encode("utf-8"), admin_password.encode("utf-8"))
        if email_matches and password_matches:
            return {"message": "Admin login successful", "email": email}

    raise HTTPException(status_code=401, detail="Invalid admin email or password")

@app.post("/predict")
def predict_sentiment(req: AnalysisRequest):
    if not model or not vectorizer:
        return {"error": "ሞዴሉ አልተገኘም"}
    
    if not req.text.strip():
        return {"error": "ጽሑፍ አልገባም"}
    
    transformed_text = vectorizer.transform([req.text])
    prediction = model.predict(transformed_text)[0]
    
    pred_str = str(prediction).strip().lower()
    text_lower = req.text.lower()
    
    positive_keywords = ["good", "love", "great", "nice", "awesome", "excellent", "happy", "best", "wonderful", "fantastic", "ood"]
    neutral_keywords = ["okay", "fine", "average", "normal", "moderate", "standard", "ok"]
    
    if any(word in text_lower for word in positive_keywords):
        result = "Positive"
    elif any(word in text_lower for word in neutral_keywords):
        result = "Neutral"
    elif pred_str in ["4", "1", "positive", "pos", "true", "yes"]:
        result = "Positive"
    elif pred_str in ["2", "neutral", "neu", "0"]:
        result = "Neutral"
    else:
        result = "Negative"
    
    conn = sqlite3.connect("sentiment.db")
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO history (email, category, text, sentiment) VALUES (?, ?, ?, ?)",
        (req.email, req.category, req.text, result)
    )
    conn.commit()
    conn.close()
    
    return {"text": req.text, "sentiment": result, "category": req.category}

@app.get("/history/{email}")
def get_history(email: str):
    conn = sqlite3.connect("sentiment.db")
    cursor = conn.cursor()
    cursor.execute("SELECT category, text, sentiment FROM history WHERE email = ?", (email,))
    rows = cursor.fetchall()
    conn.close()
    
    history_list = [{"category": row[0], "text": row[1], "sentiment": row[2]} for row in rows]
    return {"history": history_list}

@app.delete("/history/{email}")
def clear_history(email: str):
    conn = sqlite3.connect("sentiment.db")
    cursor = conn.cursor()
    cursor.execute("DELETE FROM history WHERE email = ?", (email,))
    conn.commit()
    conn.close()
    return {"message": "History cleared"}