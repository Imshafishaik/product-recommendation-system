import os
import sys
import json
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from models.database import get_db, hash_password, init_db

SELLER_CATEGORIES = {
    "oHBvRPOIvGrv5iFlbCBF": "Massage & Bien-être",
    "FwD3HJoKyrbmEYYmdhQj": "Boulangerie & Pâtisserie",
    "DrppGDZuVz3GPMMicIbL": "Café & Boissons",
    "84IQH4GvjJRSmNtVNro2": "Coiffure & Beauté",
    "5kMQCtbAh7ziru8vvqMX": "Livres & Culture",
    "ecQwP1oRxxhfoPRcEtSP": "Fleurs & Décoration",
    "x0K9TGlB7Tkr69YZ8tME": "Restauration & Gastronomie",
    "MNveRulwhmSG1MSOXLTA": "Yoga & Fitness",
}

SELLER_DESCRIPTIONS = {
    "oHBvRPOIvGrv5iFlbCBF": "Massage relaxant aux huiles essentielles et soins bien-être",
    "FwD3HJoKyrbmEYYmdhQj": "Pains traditionnels au levain et viennoiseries pur beurre",
    "DrppGDZuVz3GPMMicIbL": "Cafés de spécialité torréfiés sur place et thés bio",
    "84IQH4GvjJRSmNtVNro2": "Coupes tendance, colorations naturelles et soins capillaires",
    "5kMQCtbAh7ziru8vvqMX": "Romans, bandes dessinées et papeterie artisanale",
    "ecQwP1oRxxhfoPRcEtSP": "Bouquets champêtres et compositions florales de saison",
    "x0K9TGlB7Tkr69YZ8tME": "Cuisine bistronomique maison avec produits frais du marché",
    "MNveRulwhmSG1MSOXLTA": "Cours de yoga Vinyasa, Hatha et séances de méditation",
}

def segment_for(recency_days: int, freq: int, monetary: float) -> tuple[str, int]:
    """Calibrated RFM segmentation for the 50 Loyum customers."""
    if recency_days <= 30 and (freq >= 7 or monetary >= 600.0):
        score = min(98, 70 + freq * 2 + int(monetary // 100))
        return "Loyal", score
    if recency_days > 120:
        score = max(15, 50 - recency_days // 4)
        return "Inactive", score
    if recency_days > 45:
        score = max(28, 70 - recency_days // 2)
        return "At risk", score
    if freq <= 4 and recency_days <= 45:
        score = min(76, 50 + freq * 4)
        return "New", score
    score = min(88, 55 + freq * 2)
    return "Growing", score


def seed_loyum_database():
    data_path = os.path.join(BASE_DIR, "data", "loyum_transactions.json")
    if not os.path.exists(data_path):
        raise FileNotFoundError(f"Missing {data_path}")

    with open(data_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    sellers = data["sellers"]
    users = data["users"]
    transactions = data["transactions"]

    init_db()
    conn = get_db()
    cur = conn.cursor()

    print(f"Connecting to database (is_postgres={conn.is_postgres})...")

    # Clear existing application data (preserve users if demo exists)
    cur.execute("DELETE FROM cart_items")
    cur.execute("DELETE FROM cart_events")
    cur.execute("DELETE FROM jobs")
    cur.execute("DELETE FROM campaigns")
    cur.execute("DELETE FROM transactions")
    cur.execute("DELETE FROM customers")
    cur.execute("DELETE FROM products")

    now_iso = datetime.now(timezone.utc).isoformat()

    # 1. Ensure demo user exists
    cur.execute("SELECT id FROM users WHERE email = ?", ("demo@mindsit.com",))
    if not cur.fetchone():
        cur.execute(
            "INSERT INTO users (id, email, name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("usr_001", "demo@mindsit.com", "Amelie Laurent", "Administrator", hash_password("demo123"), now_iso)
        )
    conn.commit()

    # 2. Insert Products: 8 Seller Offerings + 24 Rewards = 32 items
    product_rows = []
    for s_id, s_info in sellers.items():
        s_name = s_info["name"]
        cat = SELLER_CATEGORIES.get(s_id, "Commerce Local")
        desc = SELLER_DESCRIPTIONS.get(s_id, f"Visite et bon d'achat {s_name}")
        
        # Primary seller pass
        product_rows.append((
            f"seller_{s_id}",
            f"{s_name} - Bon d'Achat",
            cat,
            50.0,
            desc,
            now_iso
        ))

        # Rewards (Cadeau 1, Cadeau 2, Cadeau Premium)
        for r in s_info.get("rewards", []):
            r_id = r["rewardId"]
            r_title = r["title"]
            r_val = float(r.get("valueYum", 100.0))
            if "1" in r_title:
                tier_desc = f"Récompense découverte offerte par {s_name}"
            elif "2" in r_title:
                tier_desc = f"Pack fidélité exclusif offert par {s_name}"
            else:
                tier_desc = f"Expérience premium prestige offerte par {s_name}"

            product_rows.append((
                r_id,
                f"{s_name} - {r_title}",
                cat,
                r_val,
                tier_desc,
                now_iso
            ))

    for p in product_rows:
        cur.execute(
            "INSERT INTO products (id, name, category, price, reason, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            p
        )
    conn.commit()
    print(f"Inserted {len(product_rows)} products into products table.")

    # 3. Calculate RFM metrics for the 50 customers from transactions
    ref_date = datetime(2026, 11, 2, tzinfo=timezone.utc)
    user_tx_map = {uid: [] for uid in users}
    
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

    customer_rows = []
    for uid, uinfo in users.items():
        name = uinfo["name"]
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

        segment, health_score = segment_for(recency, freq, monetary)
        customer_rows.append((
            uid,
            name,
            email,
            segment,
            health_score,
            freq,
            monetary,
            recency,
            now_iso
        ))

    for c in customer_rows:
        cur.execute(
            """INSERT INTO customers (id, name, email, segment, health_score, frequency, monetary, recency_days, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            c
        )
    conn.commit()
    print(f"Inserted {len(customer_rows)} customers into customers table.")

    # 4. Insert Transactions: 351 real transactions
    tx_count = 0
    for tx_id, tx in transactions.items():
        uid = tx.get("userRef", "").replace("users/", "")
        sid = tx.get("sellerRef", "").replace("sellers/", "")
        amount = float(tx.get("value", 0.0))
        d_str = tx.get("date") or tx.get("rewardRequestedAt") or now_iso
        
        # If reward pickup, product_id is the exact rewardId
        if "rewardId" in tx:
            prod_id = tx["rewardId"]
        else:
            prod_id = f"seller_{sid}"

        cur.execute(
            "INSERT INTO transactions (id, customer_id, product_id, amount, purchased_at) VALUES (?, ?, ?, ?, ?)",
            (tx_id, uid, prod_id, amount, d_str)
        )
        tx_count += 1

    conn.commit()
    print(f"Inserted {tx_count} transactions into transactions table.")

    # 5. Insert Retention Campaigns
    cur.execute(
        "INSERT INTO campaigns (campaign_id, name, segment, status, estimated_recipients, lift_rate, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("cmp_loyum_01", "Reactivation: 100 YUM Massage & Café", "At risk", "sent", 15, "28%", now_iso)
    )
    cur.execute(
        "INSERT INTO campaigns (campaign_id, name, segment, status, estimated_recipients, lift_rate, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("cmp_loyum_02", "VIP Privilège: Cadeau 2 Multi-Commerces", "Loyal", "sent", 15, "34%", now_iso)
    )
    cur.execute(
        "INSERT INTO campaigns (campaign_id, name, segment, status, estimated_recipients, lift_rate, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("cmp_loyum_03", "Bienvenue Loyum: Premier Cadeau Offert", "New", "active", 6, "19%", now_iso)
    )
    cur.execute(
        "INSERT INTO campaigns (campaign_id, name, segment, status, estimated_recipients, lift_rate, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("cmp_loyum_04", "Escapade Gourmande: Bistrot & Boulangerie", "Growing", "draft", 8, "Ready", now_iso)
    )
    conn.commit()

    conn.close()
    print("Database seeding completed successfully.")


if __name__ == "__main__":
    seed_loyum_database()
