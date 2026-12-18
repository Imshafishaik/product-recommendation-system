import json
import math
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

try:
    from models.database import get_db
except ModuleNotFoundError as exc:
    if exc.name == "models":
        raise
    import sqlite3

    def get_db():
        db_path = os.path.join(BASE_DIR, "recommendation_engine.db")
        if not os.path.exists(db_path):
            raise FileNotFoundError(f"SQLite database not found at {db_path}")
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        return conn


def _parse_iso(value: str | None) -> datetime:
    if not value:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return datetime.min.replace(tzinfo=timezone.utc)


def _train_item_cosine(
    user_train_weights: dict[str, dict[str, float]],
) -> tuple[dict[str, float], dict[str, dict[str, float]]]:
    """Computes squared item norms and pairwise dot products on weighted interactions."""
    item_norm2: dict[str, float] = defaultdict(float)
    dot: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))

    for weights in user_train_weights.values():
        items = list(weights.items())
        for i, (p1, w1) in enumerate(items):
            item_norm2[p1] += w1 * w1
            for p2, w2 in items[i + 1 :]:
                prod = w1 * w2
                dot[p1][p2] += prod
                dot[p2][p1] += prod

    return item_norm2, dot


def _cosine_sim(
    p1: str,
    p2: str,
    item_norm2: dict[str, float],
    dot: dict[str, dict[str, float]],
) -> float:
    if p1 == p2:
        return 1.0
    d = dot.get(p1, {}).get(p2, 0.0)
    if d <= 0.0:
        return 0.0
    denom = math.sqrt(item_norm2.get(p1, 0.0) * item_norm2.get(p2, 0.0))
    return d / denom if denom > 0.0 else 0.0


def _score_recommendations(
    recs: list[str],
    relevant: set[str],
    k_eff: int,
) -> tuple[float, float, float, float]:
    hits = len(set(recs) & relevant)
    precision = hits / max(1, k_eff)
    recall = hits / len(relevant)
    hit_rate = 1.0 if hits > 0 else 0.0

    mrr = 0.0
    for idx, pid in enumerate(recs, start=1):
        if pid in relevant:
            mrr = 1.0 / idx
            break

    return precision, recall, hit_rate, mrr


def evaluate_recommendation_model(
    k: int = 5,
    train_ratio: float = 0.8,
    exclude_seen: bool = True,
) -> dict[str, Any]:
    """
    Offline temporal evaluation comparing item-to-item collaborative filtering
    against a popularity baseline on persisted transaction histories.
    """
    k = max(1, int(k))
    train_ratio = min(max(float(train_ratio), 0.5), 0.95)

    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM products")
        catalog_ids = {row["id"] for row in cur.fetchall()}

        cur.execute(
            "SELECT customer_id, product_id, purchased_at FROM transactions"
        )
        tx_rows = [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()

    all_product_ids = sorted(catalog_ids | {r["product_id"] for r in tx_rows})
    if not tx_rows or not all_product_ids:
        return {
            "status": "no_data",
            "k": k,
            "train_ratio": train_ratio,
            "exclude_seen": exclude_seen,
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "message": "No transactions or products found in database.",
        }

    tx_by_user: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in tx_rows:
        tx_by_user[row["customer_id"]].append(row)

    user_train_weights: dict[str, dict[str, float]] = defaultdict(
        lambda: defaultdict(float)
    )
    user_test_items: dict[str, set[str]] = {}
    popularity: dict[str, int] = defaultdict(int)

    for cid, user_txs in tx_by_user.items():
        user_txs.sort(key=lambda t: _parse_iso(t.get("purchased_at")))
        if len(user_txs) < 2:
            for t in user_txs:
                pid = t["product_id"]
                user_train_weights[cid][pid] += 2.0
                popularity[pid] += 1
            continue

        split_idx = max(1, min(len(user_txs) - 1, int(len(user_txs) * train_ratio)))
        train_txs = user_txs[:split_idx]
        test_txs = user_txs[split_idx:]

        for t in train_txs:
            pid = t["product_id"]
            user_train_weights[cid][pid] += 2.0
            popularity[pid] += 1

        user_test_items[cid] = {t["product_id"] for t in test_txs}

    item_norm2, dot = _train_item_cosine(user_train_weights)
    popular_ranked = sorted(
        all_product_ids,
        key=lambda pid: (-popularity[pid], pid),
    )

    metrics = {
        "collaborative_filtering": {"p": 0.0, "r": 0.0, "hr": 0.0, "mrr": 0.0, "cov": set()},
        "popularity_baseline": {"p": 0.0, "r": 0.0, "hr": 0.0, "mrr": 0.0, "cov": set()},
    }
    evaluated_users = 0
    skipped_users = 0

    for cid, test_items in user_test_items.items():
        train_items = set(user_train_weights[cid].keys())
        if exclude_seen:
            relevant = test_items - train_items
            candidates = [pid for pid in all_product_ids if pid not in train_items]
        else:
            relevant = test_items
            candidates = all_product_ids

        if not relevant or not candidates:
            skipped_users += 1
            continue

        k_eff = min(k, len(candidates))

        cf_scored = [
            (
                cand,
                max(
                    (_cosine_sim(cand, pid, item_norm2, dot) for pid in train_items),
                    default=0.0,
                ),
            )
            for cand in candidates
        ]
        cf_scored.sort(key=lambda item: (-item[1], -popularity[item[0]], item[0]))
        cf_recs = [pid for pid, _ in cf_scored[:k_eff]]

        candidate_set = set(candidates)
        pop_recs = [pid for pid in popular_ranked if pid in candidate_set][:k_eff]

        p, r, hr, mrr = _score_recommendations(cf_recs, relevant, k_eff)
        metrics["collaborative_filtering"]["p"] += p
        metrics["collaborative_filtering"]["r"] += r
        metrics["collaborative_filtering"]["hr"] += hr
        metrics["collaborative_filtering"]["mrr"] += mrr
        metrics["collaborative_filtering"]["cov"].update(cf_recs)

        p, r, hr, mrr = _score_recommendations(pop_recs, relevant, k_eff)
        metrics["popularity_baseline"]["p"] += p
        metrics["popularity_baseline"]["r"] += r
        metrics["popularity_baseline"]["hr"] += hr
        metrics["popularity_baseline"]["mrr"] += mrr
        metrics["popularity_baseline"]["cov"].update(pop_recs)

        evaluated_users += 1

    def _finalize(bucket: dict[str, Any]) -> dict[str, float]:
        if evaluated_users == 0:
            return {
                f"precision_at_{k}": 0.0,
                f"recall_at_{k}": 0.0,
                f"hit_rate_at_{k}": 0.0,
                f"mrr_at_{k}": 0.0,
                "catalog_coverage": 0.0,
            }
        return {
            f"precision_at_{k}": round(bucket["p"] / evaluated_users, 4),
            f"recall_at_{k}": round(bucket["r"] / evaluated_users, 4),
            f"hit_rate_at_{k}": round(bucket["hr"] / evaluated_users, 4),
            f"mrr_at_{k}": round(bucket["mrr"] / evaluated_users, 4),
            "catalog_coverage": round(len(bucket["cov"]) / len(all_product_ids), 4),
        }

    return {
        "status": "ok" if evaluated_users > 0 else "insufficient_test_users",
        "k": k,
        "train_ratio": train_ratio,
        "exclude_seen": exclude_seen,
        "dataset": {
            "total_transactions": len(tx_rows),
            "total_customers": len(tx_by_user),
            "total_products": len(all_product_ids),
            "evaluable_customers": evaluated_users,
            "skipped_customers": skipped_users,
        },
        "models": {
            "collaborative_filtering": _finalize(metrics["collaborative_filtering"]),
            "popularity_baseline": _finalize(metrics["popularity_baseline"]),
        },
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
    }


if __name__ == "__main__":
    print(json.dumps(evaluate_recommendation_model(k=5, exclude_seen=True), indent=2))
