import hashlib
import hmac
import json
import os
import secrets
from contextlib import contextmanager

import psycopg2
import psycopg2.errors
from dotenv import load_dotenv
from psycopg2.extras import RealDictCursor

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "")
PASSWORD_ITERATIONS = 200_000
RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


@contextmanager
def get_cursor():
    if not DATABASE_URL:
        raise RuntimeError("Falta DATABASE_URL en el .env")
    connection = psycopg2.connect(DATABASE_URL, connect_timeout=10)
    try:
        with connection:
            with connection.cursor(cursor_factory=RealDictCursor) as cursor:
                yield cursor
    finally:
        connection.close()


def init_db():
    with get_cursor() as cursor:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
            CREATE UNIQUE INDEX IF NOT EXISTS users_username_lower ON users (LOWER(username));
            ALTER TABLE users ADD COLUMN IF NOT EXISTS recovery_hash TEXT;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS recovery_salt TEXT;

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );

            CREATE TABLE IF NOT EXISTS prospects (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                category TEXT,
                zone TEXT,
                address TEXT,
                phone TEXT,
                email TEXT,
                website TEXT,
                instagram TEXT,
                signals TEXT,
                diagnosis TEXT,
                message TEXT,
                status TEXT NOT NULL DEFAULT 'new',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                UNIQUE (user_id, name, zone)
            );

            ALTER TABLE users ENABLE ROW LEVEL SECURITY;
            ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;
            ALTER TABLE prospects ENABLE ROW LEVEL SECURITY;
            """
        )


def hash_password(password, salt):
    hashed = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PASSWORD_ITERATIONS)
    return hashed.hex()


def normalize_recovery_code(code):
    return "".join(character for character in code.upper() if character.isalnum())


def new_recovery_code():
    raw = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(12))
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"


def set_recovery_code(user_id):
    code = new_recovery_code()
    salt = secrets.token_hex(16)
    with get_cursor() as cursor:
        cursor.execute(
            "UPDATE users SET recovery_hash = %s, recovery_salt = %s WHERE id = %s",
            (hash_password(normalize_recovery_code(code), salt), salt, user_id),
        )
    return code


def reset_password_with_code(username, recovery_code, new_password):
    with get_cursor() as cursor:
        cursor.execute(
            "SELECT id, recovery_hash, recovery_salt FROM users WHERE LOWER(username) = LOWER(%s)",
            (username.strip(),),
        )
        user = cursor.fetchone()

    if user is None or not user["recovery_hash"]:
        return None
    candidate = hash_password(normalize_recovery_code(recovery_code), user["recovery_salt"])
    if not hmac.compare_digest(user["recovery_hash"], candidate):
        return None

    salt = secrets.token_hex(16)
    with get_cursor() as cursor:
        cursor.execute(
            "UPDATE users SET password_hash = %s, salt = %s WHERE id = %s",
            (hash_password(new_password, salt), salt, user["id"]),
        )
        cursor.execute("DELETE FROM sessions WHERE user_id = %s", (user["id"],))
    return user["id"]


def create_user(username, password, password_hash=None, salt=None):
    if password_hash is None:
        salt = secrets.token_hex(16)
        password_hash = hash_password(password, salt)
    try:
        with get_cursor() as cursor:
            cursor.execute(
                "INSERT INTO users (username, password_hash, salt) VALUES (%s, %s, %s) RETURNING id",
                (username.strip(), password_hash, salt),
            )
            return cursor.fetchone()["id"]
    except psycopg2.errors.UniqueViolation:
        return None


def get_user_id(username):
    with get_cursor() as cursor:
        cursor.execute("SELECT id FROM users WHERE LOWER(username) = LOWER(%s)", (username.strip(),))
        user = cursor.fetchone()
    return user["id"] if user else None


def authenticate(username, password):
    with get_cursor() as cursor:
        cursor.execute(
            "SELECT id, password_hash, salt FROM users WHERE LOWER(username) = LOWER(%s)",
            (username.strip(),),
        )
        user = cursor.fetchone()
    if user is None:
        return None
    if not hmac.compare_digest(user["password_hash"], hash_password(password, user["salt"])):
        return None
    return user["id"]


def create_session(user_id):
    token = secrets.token_urlsafe(32)
    with get_cursor() as cursor:
        cursor.execute("INSERT INTO sessions (token, user_id) VALUES (%s, %s)", (token, user_id))
    return token


def get_user_by_token(token):
    with get_cursor() as cursor:
        cursor.execute(
            """
            SELECT users.id, users.username FROM sessions
            JOIN users ON users.id = sessions.user_id
            WHERE sessions.token = %s
            """,
            (token,),
        )
        user = cursor.fetchone()
    return dict(user) if user else None


def delete_session(token):
    with get_cursor() as cursor:
        cursor.execute("DELETE FROM sessions WHERE token = %s", (token,))


def save_prospect(user_id, prospect):
    with get_cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO prospects
                (user_id, name, category, zone, address, phone, email, website, instagram,
                 signals, diagnosis, message, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (user_id, name, zone) DO NOTHING
            RETURNING id
            """,
            (
                user_id,
                prospect["name"].strip(),
                prospect.get("category", ""),
                prospect.get("zone", ""),
                prospect.get("address", ""),
                prospect.get("phone", ""),
                prospect.get("email", ""),
                prospect.get("website", ""),
                prospect.get("instagram", ""),
                json.dumps(prospect.get("signals", []), ensure_ascii=False),
                prospect.get("diagnosis", ""),
                prospect.get("message", ""),
                prospect.get("status", "new"),
            ),
        )
        row = cursor.fetchone()
    return row["id"] if row else None


def list_prospects(user_id, status=None):
    query = "SELECT * FROM prospects WHERE user_id = %s"
    params = [user_id]
    if status:
        query += " AND status = %s"
        params.append(status)
    query += " ORDER BY created_at DESC, id DESC"

    with get_cursor() as cursor:
        cursor.execute(query, params)
        rows = cursor.fetchall()

    prospects = []
    for row in rows:
        prospect = dict(row)
        prospect["signals"] = json.loads(prospect["signals"] or "[]")
        prospect["created_at"] = prospect["created_at"].isoformat()
        prospects.append(prospect)
    return prospects


def list_known_names(user_id, zone):
    with get_cursor() as cursor:
        cursor.execute("SELECT name FROM prospects WHERE user_id = %s AND zone = %s", (user_id, zone))
        rows = cursor.fetchall()
    return [row["name"] for row in rows]


def update_prospect(user_id, prospect_id, status=None, message=None):
    with get_cursor() as cursor:
        cursor.execute("SELECT id FROM prospects WHERE id = %s AND user_id = %s", (prospect_id, user_id))
        if cursor.fetchone() is None:
            return False
        if status is not None:
            cursor.execute("UPDATE prospects SET status = %s WHERE id = %s", (status, prospect_id))
        if message is not None:
            cursor.execute("UPDATE prospects SET message = %s WHERE id = %s", (message, prospect_id))
    return True
