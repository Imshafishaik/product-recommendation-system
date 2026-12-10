import os
import sys
import hashlib
import json
import random
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse, unquote

# Ensure local venv site-packages is in sys.path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
venv_site_packages = os.path.join(BASE_DIR, ".venv/lib/python3.12/site-packages")
if os.path.exists(venv_site_packages) and venv_site_packages not in sys.path:
    sys.path.insert(0, venv_site_packages)

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    HAS_PSYCOPG2 = True
except ImportError:
    HAS_PSYCOPG2 = False

import sqlite3

# ─────────────────────────────────────────────────────────────
# Database configuration (Aiven PostgreSQL)
# Set DATABASE_URL in your environment, e.g.:
#   export DATABASE_URL="postgres://avnadmin:YOUR_PASSWORD@pg-1497dd42-awsacc7860-f268.f.aivencloud.com:13613/defaultdb?sslmode=require"
# ─────────────────────────────────────────────────────────────
RAW_DB_URL = os.getenv("DATABASE_URL", "")
if RAW_DB_URL.startswith("jdbc:"):
    RAW_DB_URL = RAW_DB_URL[5:]

if RAW_DB_URL:
    _parsed = urlparse(RAW_DB_URL)
    PG_HOST = _parsed.hostname
    PG_PORT = _parsed.port or 5432
    PG_USER = unquote(_parsed.username or "avnadmin")
    PG_PASSWORD = unquote(_parsed.password or "")
    PG_DB = (_parsed.path or "/defaultdb").lstrip("/") or "defaultdb"
else:
    PG_HOST = os.getenv("POSTGRES_HOST", "pg-1497dd42-awsacc7860-f268.f.aivencloud.com")
    PG_PORT = int(os.getenv("POSTGRES_PORT", "13613"))
    PG_USER = os.getenv("POSTGRES_USER", "avnadmin")
    PG_PASSWORD = os.getenv("POSTGRES_PASSWORD", "")
    PG_DB = os.getenv("POSTGRES_DB", "defaultdb")

# Aiven requires SSL
PG_SSLMODE = os.getenv("POSTGRES_SSLMODE", "require")

SQLITE_PATH = os.path.join(BASE_DIR, "recommendation_engine.db")


class DBConnection:
    """Unified wrapper around psycopg2 or sqlite3 connection."""
    def __init__(self, raw_conn: Any, is_postgres: bool):
        self.raw_conn = raw_conn
        self.is_postgres = is_postgres

    def cursor(self):
        if self.is_postgres:
            return PostgresCursorWrapper(self.raw_conn.cursor(cursor_factory=RealDictCursor))
        return SQLiteCursorWrapper(self.raw_conn.cursor())

    def commit(self):
        self.raw_conn.commit()

    def rollback(self):
        self.raw_conn.rollback()

    def close(self):
        self.raw_conn.close()


class RowWrapper:
    """Supports both dictionary key access (row['id']) and integer indexing (row[0])."""
    def __init__(self, data: dict):
        self._data = data
        self._values = list(data.values())

    def __getitem__(self, item):
        if isinstance(item, int):
            return self._values[item]
        return self._data[item]

    def __contains__(self, key):
        return key in self._data

    def get(self, key, default=None):
        return self._data.get(key, default)

    def keys(self):
        return self._data.keys()

    def values(self):
        return self._data.values()

    def items(self):
        return self._data.items()

    def __iter__(self):
        return iter(self._data)

    def __len__(self):
        return len(self._data)

    def __repr__(self):
        return repr(self._data)


class PostgresCursorWrapper:
    """Translates SQL syntax and placeholders for PostgreSQL."""
    def __init__(self, cur):
        self.cur = cur

    def execute(self, sql: str, params: Any = None):
        pg_sql = sql.replace("?", "%s")
        if params is not None:
            if isinstance(params, list):
                params = tuple(params)
            return self.cur.execute(pg_sql, params)
        return self.cur.execute(pg_sql)

    def fetchone(self):
        row = self.cur.fetchone()
        return RowWrapper(dict(row)) if row is not None else None

    def fetchall(self):
        rows = self.cur.fetchall()
        return [RowWrapper(dict(r)) for r in rows]

    def close(self):
        self.cur.close()


class SQLiteCursorWrapper:
    """Wraps SQLite cursor with consistent row mapping."""
    def __init__(self, cur):
        self.cur = cur

    def execute(self, sql: str, params: Any = None):
        sqlite_sql = sql.replace("%s", "?")
        if params is not None:
            if isinstance(params, list):
                params = tuple(params)
            return self.cur.execute(sqlite_sql, params)
        return self.cur.execute(sqlite_sql)

    def fetchone(self):
        return self.cur.fetchone()

    def fetchall(self):
        return self.cur.fetchall()

    def close(self):
        self.cur.close()


def get_db() -> DBConnection:
    """Returns an active connection to the Aiven PostgreSQL database,
    falling back to local SQLite if PostgreSQL is unavailable."""
    if HAS_PSYCOPG2:
        try:
            conn_kwargs: dict[str, Any] = {
                "dbname": PG_DB,
                "host": PG_HOST,
                "port": PG_PORT,
                "user": PG_USER,
                "sslmode": PG_SSLMODE,
                "connect_timeout": 10,
            }
            if PG_PASSWORD:
                conn_kwargs["password"] = PG_PASSWORD

            pg_conn = psycopg2.connect(**conn_kwargs)
            return DBConnection(pg_conn, is_postgres=True)
        except Exception as e:
            # Print the reason so a failed Aiven connection is not hidden
            print(f"[DB] PostgreSQL (Aiven) connection failed: {e}", file=sys.stderr)
    else:
        print("[DB] psycopg2 is not installed, using SQLite fallback.", file=sys.stderr)

    # Fallback to local SQLite if PostgreSQL is unavailable
    sqlite_conn = sqlite3.connect(SQLITE_PATH)
    sqlite_conn.row_factory = sqlite3.Row
    return DBConnection(sqlite_conn, is_postgres=False)


def hash_password(password: str) -> str:
    salt = "mindsit_salt_2025"
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return key.hex()


def verify_password(plain_password: str, hashed_or_plain: str) -> bool:
    if plain_password == hashed_or_plain:
        return True
    return hash_password(plain_password) == hashed_or_plain


CORE_PRODUCTS = [
    {"id": "seller_oHBvRPOIvGrv5iFlbCBF", "name": "Massage By Vai - Bon d'Achat", "category": "Massage & Bien-être", "price": 50.0, "reason": "Soin et massage bien-être sur mesure"},
    {"id": "iuPKdYR7osjOrU1xxDO0", "name": "Massage By Vai - Cadeau 1", "category": "Massage & Bien-être", "price": 100.0, "reason": "Récompense découverte offerte par Massage By Vai"},
    {"id": "CzUZREN68k4tUNpfZ46p", "name": "Massage By Vai - Cadeau 2", "category": "Massage & Bien-être", "price": 250.0, "reason": "Pack fidélité exclusif offert par Massage By Vai"},
    {"id": "dJQIPvjiQvlb5lZXOIgf", "name": "Massage By Vai - Cadeau Premium", "category": "Massage & Bien-être", "price": 500.0, "reason": "Expérience prestige offerte par Massage By Vai"},
    {"id": "seller_DrppGDZuVz3GPMMicIbL", "name": "Café des Arts - Dégustation Café", "category": "Café & Boissons", "price": 25.0, "reason": "Cafés de spécialité torréfiés sur place"},
    {"id": "lkhU7QNqtUPQZIqpTdU7", "name": "Café des Arts - Cadeau 1", "category": "Café & Boissons", "price": 100.0, "reason": "Café grand cru & gourmandise artisanale"},
    {"id": "w7EAdnkGEiNgQI7W4E4P", "name": "Café des Arts - Cadeau 2", "category": "Café & Boissons", "price": 250.0, "reason": "Pack dégustation grains rares & pâtisseries"},
    {"id": "XSKc1itTnzphAq0jT7qG", "name": "Café des Arts - Cadeau Premium", "category": "Café & Boissons", "price": 500.0, "reason": "Expérience barista privée & torréfaction exclusive"},
    {"id": "seller_x0K9TGlB7Tkr69YZ8tME", "name": "Bistrot Chez Marcel - Formule Bistrot", "category": "Restauration & Gastronomie", "price": 45.0, "reason": "Cuisine bistronomique maison avec produits frais"},
    {"id": "s4RjAh8MFPuafjwPsept", "name": "Bistrot Chez Marcel - Cadeau 1", "category": "Restauration & Gastronomie", "price": 100.0, "reason": "Menu déjeuner terroir & dessert maison"},
    {"id": "fcyBFSOZsPTqlXejhWbv", "name": "Bistrot Chez Marcel - Cadeau 2", "category": "Restauration & Gastronomie", "price": 250.0, "reason": "Dîner dégustation pour deux avec accords mets & vins"},
    {"id": "jVWsdRTQOHuMUHvi8wsL", "name": "Bistrot Chez Marcel - Cadeau Premium", "category": "Restauration & Gastronomie", "price": 500.0, "reason": "Table du chef et menu d'exception pour 4 personnes"},
    {"id": "seller_MNveRulwhmSG1MSOXLTA", "name": "Yoga Studio Lotus - Pass Séance", "category": "Yoga & Fitness", "price": 80.0, "reason": "Cours de yoga Vinyasa et méditation guidée"},
    {"id": "eSCOStSs3dErO7Qyyolq", "name": "Yoga Studio Lotus - Cadeau 1", "category": "Yoga & Fitness", "price": 100.0, "reason": "Séance découverte yoga & thé infusion bio"},
    {"id": "z7MbHiOpJ6R0JEDKyTmv", "name": "Yoga Studio Lotus - Cadeau 2", "category": "Yoga & Fitness", "price": 250.0, "reason": "Carnet 5 cours de yoga & serviette mat de yoga"},
    {"id": "0k6ScHdsTsZ8RgifcFmC", "name": "Yoga Studio Lotus - Cadeau Premium", "category": "Yoga & Fitness", "price": 500.0, "reason": "Abonnement mensuel illimité & atelier bien-être"},
    {"id": "seller_5kMQCtbAh7ziru8vvqMX", "name": "Librairie La Plume - Chèque Lecture", "category": "Livres & Culture", "price": 35.0, "reason": "Romans, beaux livres et papeterie artisanale"},
    {"id": "kMtsYfZPJpsA5w3x4Gxb", "name": "Librairie La Plume - Cadeau 1", "category": "Livres & Culture", "price": 100.0, "reason": "Roman coup de cœur libraire & tote bag littéraire"},
    {"id": "OLz9shdDjP62HdIzdqhj", "name": "Librairie La Plume - Cadeau 2", "category": "Livres & Culture", "price": 250.0, "reason": "Coffret club de lecture & carnet en cuir fait main"},
    {"id": "mU8w5cn0u5gb16jc5Kv3", "name": "Librairie La Plume - Cadeau Premium", "category": "Livres & Culture", "price": 500.0, "reason": "Édition reliée de collection numérotée"},
    {"id": "seller_84IQH4GvjJRSmNtVNro2", "name": "Salon Coiffure Élégance - Bon Coiffure", "category": "Coiffure & Beauté", "price": 65.0, "reason": "Coupes tendance et soins capillaires professionnels"},
    {"id": "sGY3C2eOM06dWT0y3OOB", "name": "Salon Coiffure Élégance - Cadeau 1", "category": "Coiffure & Beauté", "price": 100.0, "reason": "Shampooing traitant, coupe & coiffage styliste"},
    {"id": "qMZVR3E9xRWpgZr1iV8B", "name": "Salon Coiffure Élégance - Cadeau 2", "category": "Coiffure & Beauté", "price": 250.0, "reason": "Soin botox capillaire & brushing haute tenue"},
    {"id": "H4QLl9QCGmbWuyUbmgHY", "name": "Salon Coiffure Élégance - Cadeau Premium", "category": "Coiffure & Beauté", "price": 500.0, "reason": "Relooking complet, balayage sur mesure & rituel spa"},
    {"id": "seller_FwD3HJoKyrbmEYYmdhQj", "name": "Boulangerie Le Fournil - Pass Quotidien", "category": "Boulangerie & Pâtisserie", "price": 15.0, "reason": "Pain artisanal au levain et viennoiseries pur beurre"},
    {"id": "qpXc5hcHPOEVBljOlOAE", "name": "Boulangerie Le Fournil - Cadeau 1", "category": "Boulangerie & Pâtisserie", "price": 100.0, "reason": "Panier petit-déjeuner gourmand & brioche maison"},
    {"id": "toDOE5C3VEgPRqfNiIu7", "name": "Boulangerie Le Fournil - Cadeau 2", "category": "Boulangerie & Pâtisserie", "price": 250.0, "reason": "Sélection pâtisseries fines & pains spéciaux pour la semaine"},
    {"id": "4kkePyezaMGGqbWbad3u", "name": "Boulangerie Le Fournil - Cadeau Premium", "category": "Boulangerie & Pâtisserie", "price": 500.0, "reason": "Atelier boulangerie privée & corbeille artisanale"},
    {"id": "seller_ecQwP1oRxxhfoPRcEtSP", "name": "Fleuriste Pétales - Bouquet Signature", "category": "Fleurs & Décoration", "price": 40.0, "reason": "Compositions florales de saison et plantes d'intérieur"},
    {"id": "YUNdUVw4YRw81aQ1FeBv", "name": "Fleuriste Pétales - Cadeau 1", "category": "Fleurs & Décoration", "price": 100.0, "reason": "Bouquet champêtre de fleurs fraîches locales"},
    {"id": "iD8WOpEx9pCwB8PM1BnJ", "name": "Fleuriste Pétales - Cadeau 2", "category": "Fleurs & Décoration", "price": 250.0, "reason": "Centre de table floral d'exception & vase artisanal"},
    {"id": "PIeqHk8NdsQxXKmm9vtH", "name": "Fleuriste Pétales - Cadeau Premium", "category": "Fleurs & Décoration", "price": 500.0, "reason": "Abonnement floral trimestriel livré à domicile"},
]

DEMO_CUSTOMERS = [
    {"id": "4bvUmQBFO9r13kl8Bwr0RkCwwLeh", "name": "Alexis Bellurier", "email": "alexis.bellurier@loyum.com", "segment": "At risk", "health_score": 62, "frequency": 8, "monetary": 435.0, "recency_days": 20},
    {"id": "pc6RLlbo0fFeWaVUqG2KVasfSq8Z", "name": "Margaux Mercier", "email": "margaux.mercier@loyum.com", "segment": "Loyal", "health_score": 98, "frequency": 11, "monetary": 1398.0, "recency_days": 7},
    {"id": "nImYJKL1sxnz5KucCaXruPcnSwvy", "name": "Julie Petit", "email": "julie.petit@loyum.com", "segment": "Loyal", "health_score": 94, "frequency": 10, "monetary": 788.0, "recency_days": 12},
    {"id": "CSMCyM4CU7TgZ0ieQCwpMSW3xD3p", "name": "Inès Durand", "email": "ines.durand@loyum.com", "segment": "Loyal", "health_score": 96, "frequency": 10, "monetary": 445.0, "recency_days": 6},
    {"id": "ykNE1wjNlN03OVxJy5mAR2JIiQzL", "name": "Hugo Morel", "email": "hugo.morel@loyum.com", "segment": "Loyal", "health_score": 92, "frequency": 9, "monetary": 481.0, "recency_days": 51},
]

FIRST_NAMES = [
    "Alexandre", "Antoine", "Arthur", "Baptiste", "Benjamin", "Charlotte", "Chloé", "Clara", "Clément",
    "Gabriel", "Hugo", "Inès", "Jules", "Léa", "Louis", "Louise", "Manon", "Mathieu", "Maxime", "Nathan",
    "Paul", "Raphaël", "Sarah", "Théo", "Valentin", "Victoire", "Victor", "Zoé", "Adrien", "Alice",
]

LAST_NAMES = [
    "Moreau", "Laurent", "Simon", "Michel", "Lefebvre", "Roux", "David", "Bertrand", "Morel", "Fournier",
    "Girard", "Bonnet", "Dupont", "Lambert", "Fontaine", "Rousseau", "Vincent", "Muller", "Faure", "Andre",
]


def seed_loyum_dataset(conn: DBConnection) -> None:
    """Seeds the 8 sellers, 24 rewards, 50 users, and 351 transactions from loyum_transactions.json."""
    data_path = os.path.join(BASE_DIR, "data", "loyum_transactions.json")
    if not os.path.exists(data_path):
        return

    try:
        with open(data_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return

    users = data.get("users", {})
    transactions = data.get("transactions", {})

    cur = conn.cursor()
    now_iso = datetime.now(timezone.utc).isoformat()
    ref_date = datetime(2026, 11, 2, tzinfo=timezone.utc)

    # 1. Clear old application data
    for tbl in ["cart_items", "cart_events", "jobs", "campaigns", "transactions", "customers", "products"]:
        try:
            cur.execute(f"DELETE FROM {tbl}")
        except Exception:
            pass

    # 2. Ensure default demo user exists
    cur.execute("SELECT id FROM users WHERE email = ?", ("demo@mindsit.com",))
    if not cur.fetchone():
        cur.execute(
            "INSERT INTO users (id, email, name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("usr_001", "demo@mindsit.com", "Amelie Laurent", "Administrator", hash_password("demo123"), now_iso)
        )

    # 3. Insert Products
    for p in CORE_PRODUCTS:
        cur.execute(
            "INSERT INTO products (id, name, category, price, reason, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (p["id"], p["name"], p["category"], p["price"], p["reason"], now_iso)
        )

    # 4. Compute RFM and insert 50 customers
    user_tx_map: dict[str, list[tuple[datetime, float]]] = {uid: [] for uid in users}
    for tx_id, tx in transactions.items():
        uid = tx.get("userRef", "").replace("users/", "")
        d_str = tx.get("date") or tx.get("rewardRequestedAt")
        val = float(tx.get("value", 0.0))
        if d_str and uid in user_tx_map:
            try:
                dt = datetime.fromisoformat(d_str)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                user_tx_map[uid].append((dt, val))
            except Exception:
                user_tx_map[uid].append((ref_date, val))

    for uid, uinfo in users.items():
        name = uinfo.get("name", uid)
        parts = name.split()
        fn = parts[0] if len(parts) > 0 else "user"
        ln = parts[-1] if len(parts) > 1 else uid[:4]
        clean_fn = fn.lower().replace("é", "e").replace("è", "e").replace("ë", "e")
        clean_ln = ln.lower().replace("é", "e").replace("è", "e").replace("ë", "e")
        email = f"{clean_fn}.{clean_ln}@loyum.com"

        tx_list = user_tx_map.get(uid, [])
        if tx_list:
            latest_dt = max(t[0] for t in tx_list)
            recency = min(abs((ref_date - latest_dt).days), 365)
            freq = len(tx_list)
            monetary = round(sum(t[1] for t in tx_list), 2)
        else:
            recency = 60
            freq = 0
            monetary = 0.0

        # RFM Segment
        if recency <= 30 and (freq >= 7 or monetary >= 600.0):
            seg, score = "Loyal", min(98, 70 + freq * 2 + int(monetary // 100))
        elif recency > 120:
            seg, score = "Inactive", max(15, 50 - recency // 4)
        elif recency > 45:
            seg, score = "At risk", max(28, 70 - recency // 2)
        elif freq <= 4 and recency <= 45:
            seg, score = "New", min(76, 50 + freq * 4)
        else:
            seg, score = "Growing", min(88, 55 + freq * 2)

        cur.execute(
            """INSERT INTO customers (id, name, email, segment, health_score, frequency, monetary, recency_days, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (uid, name, email, seg, score, freq, monetary, recency, now_iso)
        )

    # 5. Insert transactions
    for tx_id, tx in transactions.items():
        uid = tx.get("userRef", "").replace("users/", "")
        sid = tx.get("sellerRef", "").replace("sellers/", "")
        amount = float(tx.get("value", 0.0))
        d_str = tx.get("date") or tx.get("rewardRequestedAt") or now_iso
        prod_id = tx.get("rewardId") if "rewardId" in tx else f"seller_{sid}"

        cur.execute(
            "INSERT INTO transactions (id, customer_id, product_id, amount, purchased_at) VALUES (?, ?, ?, ?, ?)",
            (tx_id, uid, prod_id, amount, d_str)
        )

    # 6. Insert Campaigns
    campaign_list = [
        ("cmp_loyum_01", "Reactivation: 100 YUM Massage & Café", "At risk", "sent", 15, "28%", now_iso),
        ("cmp_loyum_02", "VIP Privilège: Cadeau 2 Multi-Commerces", "Loyal", "sent", 15, "34%", now_iso),
        ("cmp_loyum_03", "Bienvenue Loyum: Premier Cadeau Offert", "New", "active", 6, "19%", now_iso),
        ("cmp_loyum_04", "Escapade Gourmande: Bistrot & Boulangerie", "Growing", "draft", 8, "Ready", now_iso),
    ]
    for camp in campaign_list:
        cur.execute(
            "INSERT INTO campaigns (campaign_id, name, segment, status, estimated_recipients, lift_rate, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            camp
        )

    conn.commit()


def init_db():
    """Initializes tables and seeds dataset in the active database (Aiven PostgreSQL)."""
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id VARCHAR(64) PRIMARY KEY,
        email VARCHAR(255) UNIQUE NOT NULL,
        name VARCHAR(255) NOT NULL,
        role VARCHAR(64) NOT NULL,
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS customers (
        id VARCHAR(64) PRIMARY KEY,
        name VARCHAR(255) NOT NULL,
        email VARCHAR(255) NOT NULL,
        segment VARCHAR(64) NOT NULL,
        health_score INTEGER NOT NULL,
        frequency INTEGER NOT NULL,
        monetary DOUBLE PRECISION NOT NULL,
        recency_days INTEGER NOT NULL,
        created_at TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS products (
        id VARCHAR(64) PRIMARY KEY,
        name VARCHAR(255) NOT NULL,
        category VARCHAR(64) NOT NULL,
        price DOUBLE PRECISION NOT NULL,
        reason TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS transactions (
        id VARCHAR(64) PRIMARY KEY,
        customer_id VARCHAR(64) NOT NULL,
        product_id VARCHAR(64) NOT NULL,
        amount DOUBLE PRECISION NOT NULL,
        purchased_at TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS cart_events (
        id VARCHAR(64) PRIMARY KEY,
        customer_id VARCHAR(64) NOT NULL,
        product_id VARCHAR(64) NOT NULL,
        event VARCHAR(64) NOT NULL,
        occurred_at TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS cart_items (
        id VARCHAR(64) PRIMARY KEY,
        customer_id VARCHAR(64) NOT NULL,
        product_id VARCHAR(64) NOT NULL,
        added_at TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS jobs (
        job_id VARCHAR(64) PRIMARY KEY,
        status VARCHAR(64) NOT NULL,
        accepted INTEGER NOT NULL,
        customers_scored INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        completed_at TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS campaigns (
        campaign_id VARCHAR(64) PRIMARY KEY,
        name VARCHAR(255) NOT NULL,
        segment VARCHAR(64) NOT NULL,
        status VARCHAR(64) NOT NULL,
        estimated_recipients INTEGER NOT NULL,
        lift_rate VARCHAR(64),
        created_at TEXT NOT NULL
    )
    """)
    conn.commit()

    # Check if Loyum dataset is already loaded
    cur.execute("SELECT COUNT(*) as count FROM customers WHERE id = '4bvUmQBFO9r13kl8Bwr0RkCwwLeh'")
    res = cur.fetchone()
    has_loyum = (res["count"] if isinstance(res, dict) else res[0]) > 0

    if not has_loyum:
        seed_loyum_dataset(conn)

    conn.close()