import json
import os
import sys
import uuid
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


SEGMENT_RANK: dict[str, int] = {
    "Inactive": 0,
    "At risk": 1,
    "New": 2,
    "Growing": 3,
    "Loyal": 4,
}


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def detect_segment_drop(
    previous_segment: str | None,
    new_segment: str,
) -> dict[str, str] | None:
    """Returns drop metadata when a customer transitions into a riskier segment."""
    if not previous_segment or previous_segment == new_segment:
        return None
    prev_rank = SEGMENT_RANK.get(previous_segment)
    new_rank = SEGMENT_RANK.get(new_segment)
    if prev_rank is None or new_rank is None:
        return None
    if new_rank < prev_rank and new_segment in ("At risk", "Inactive"):
        severity = "high" if (previous_segment in ("Loyal", "Growing") or new_segment == "Inactive") else "medium"
        return {
            "previous_segment": previous_segment,
            "new_segment": new_segment,
            "severity": severity,
        }
    return None


def _recommended_action(segment: str, severity: str) -> str:
    if segment == "Inactive":
        return "Send winback bundle with high-value reward incentive"
    if segment == "At risk" or severity == "high":
        return "Queue targeted discount offer (15% off next order)"
    return "Send personalized product reminder based on purchase history"


def analyze_engagement_drops(
    slowdown_ratio: float = 1.5,
    min_silence_days: int = 14,
    reference_time: datetime | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    """
    Analyzes visit cadence from persisted transactions and flags customers
    whose current silence significantly exceeds their usual inter-visit gap.
    """
    now = reference_time or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, name, segment, health_score, frequency, monetary, recency_days FROM customers"
        )
        customers = {row["id"]: dict(row) for row in cur.fetchall()}

        cur.execute("SELECT customer_id, purchased_at, amount FROM transactions")
        tx_rows = [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()

    tx_dates_by_customer: dict[str, list[datetime]] = defaultdict(list)
    latest_tx_dt: datetime | None = None

    for row in tx_rows:
        dt = _parse_iso(row.get("purchased_at"))
        if dt is None:
            continue
        tx_dates_by_customer[row["customer_id"]].append(dt)
        if latest_tx_dt is None or dt > latest_tx_dt:
            latest_tx_dt = dt

    alerts: list[dict[str, Any]] = []
    repeat_visit_customers = 0
    by_segment: dict[str, int] = defaultdict(int)

    for cid, cust in customers.items():
        parsed_dates = tx_dates_by_customer.get(cid, [])
        visit_days = sorted({dt.date() for dt in parsed_dates})
        if not visit_days:
            continue

        days_since_last = max(0, (now.date() - visit_days[-1]).days)
        segment = cust["segment"]

        if len(visit_days) >= 2:
            repeat_visit_customers += 1
            gaps = [
                (visit_days[i] - visit_days[i - 1]).days
                for i in range(1, len(visit_days))
            ]
            avg_gap = sum(gaps) / len(gaps)
            threshold = max(float(min_silence_days), avg_gap * slowdown_ratio)

            if days_since_last >= threshold:
                drop_ratio = round(days_since_last / max(avg_gap, 1.0), 2)
                severity = (
                    "high"
                    if drop_ratio >= 2.5 or segment in ("At risk", "Inactive")
                    else "medium"
                )
                by_segment[segment] += 1
                alerts.append({
                    "customer_id": cid,
                    "name": cust["name"],
                    "segment": segment,
                    "health_score": cust["health_score"],
                    "alert_type": "cadence_slowdown",
                    "severity": severity,
                    "visit_days_count": len(visit_days),
                    "avg_gap_days": round(avg_gap, 1),
                    "days_since_last": days_since_last,
                    "drop_ratio": drop_ratio,
                    "recommended_action": _recommended_action(segment, severity),
                })
        elif days_since_last >= max(min_silence_days * 2, 30) and segment in ("At risk", "Inactive"):
            by_segment[segment] += 1
            alerts.append({
                "customer_id": cid,
                "name": cust["name"],
                "segment": segment,
                "health_score": cust["health_score"],
                "alert_type": "single_visit_lapse",
                "severity": "medium",
                "visit_days_count": 1,
                "avg_gap_days": None,
                "days_since_last": days_since_last,
                "drop_ratio": None,
                "recommended_action": _recommended_action(segment, "medium"),
            })

    alerts.sort(
        key=lambda a: (
            0 if a["severity"] == "high" else 1,
            -(a["drop_ratio"] or 0.0),
            -a["days_since_last"],
        )
    )

    return {
        "status": "ok",
        "parameters": {
            "slowdown_ratio": slowdown_ratio,
            "min_silence_days": min_silence_days,
        },
        "reference_time": now.isoformat(),
        "latest_transaction_at": latest_tx_dt.isoformat() if latest_tx_dt else None,
        "summary": {
            "total_customers": len(customers),
            "customers_with_repeat_visits": repeat_visit_customers,
            "alerts_count": len(alerts),
            "high_severity_count": sum(1 for a in alerts if a["severity"] == "high"),
            "medium_severity_count": sum(1 for a in alerts if a["severity"] == "medium"),
            "by_segment": dict(by_segment),
        },
        "alerts": alerts[: max(1, limit)],
    }


def trigger_retention_campaigns_for_drops(
    transitions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Queues one automatic retention campaign per downgraded target segment
    unless an automatic campaign for that segment is already queued.
    """
    if not transitions:
        return []

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in transitions:
        grouped[t["new_segment"]].append(t)

    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    created: list[dict[str, Any]] = []

    conn = get_db()
    try:
        cur = conn.cursor()
        for segment, items in grouped.items():
            cur.execute(
                "SELECT campaign_id FROM campaigns WHERE segment = ? AND status = 'queued' AND campaign_id LIKE 'cmp_auto_%' LIMIT 1",
                (segment,),
            )
            if cur.fetchone():
                continue

            seg_slug = segment.lower().replace(" ", "_")
            campaign_id = f"cmp_auto_{seg_slug}_{int(now.timestamp())}_{uuid.uuid4().hex[:6]}"
            name = f"Auto-retention: {segment} drop alert"
            count = len(items)

            cur.execute(
                "INSERT INTO campaigns (campaign_id, name, segment, status, estimated_recipients, lift_rate, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (campaign_id, name, segment, "queued", count, "Auto", now_iso),
            )
            created.append({
                "campaign_id": campaign_id,
                "name": name,
                "segment": segment,
                "status": "queued",
                "estimated_recipients": count,
                "created_at": now_iso,
            })
        conn.commit()
    finally:
        conn.close()

    return created


if __name__ == "__main__":
    print(json.dumps(analyze_engagement_drops(limit=5), indent=2))
