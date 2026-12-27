"""Order lookup and mutation layer.

This is the ONLY module the IVR engine uses to read orders. To go to production,
replace the SQLite queries below with calls to Qwipo's order API (Node.js / Spring Boot)
and keep the same function signatures; nothing else in the IVR changes.
"""
from __future__ import annotations

import re
from typing import Optional

from . import db

STATUSES = ["confirmed", "packed", "out_for_delivery", "delayed", "delivered"]
HUBS = ["Hyderabad", "Secunderabad", "Vijayawada"]

ORDER_FIELDS = ["order_id", "tracking_number", "retailer_name", "retailer_phone", "hub_city", "status", "eta",
                "distributor_open", "next_delivery_date", "items_summary", "amount_inr", "test_scenario",
                "created_at", "updated_at"]
EDITABLE_FIELDS = {"retailer_name", "retailer_phone", "hub_city", "status", "eta", "distributor_open",
                   "next_delivery_date", "items_summary", "amount_inr", "tracking_number"}


class OrderValidationError(ValueError):
    pass


def normalize_phone(raw: Optional[str]) -> str:
    """Return +91XXXXXXXXXX for Indian numbers given in any common format, '' if unusable.

    Handles '+91 98480 11111', '09848011111', '919848011111', '98480-11111'.
    """
    if not raw:
        return ""
    digits = re.sub(r"\D", "", str(raw))
    if len(digits) < 10:
        return ""
    return "+91" + digits[-10:]


def _row(r) -> dict:
    d = dict(r)
    d["distributor_open"] = bool(d["distributor_open"])
    return d


def find_retailer_by_phone(phone: str) -> Optional[dict]:
    """Return {'retailer_name', 'retailer_phone', 'latest_order'} for a caller, or None."""
    norm = normalize_phone(phone)
    if not norm:
        return None
    with db.get_conn() as conn:
        r = conn.execute(
            "SELECT * FROM orders WHERE substr(retailer_phone, -10) = ? ORDER BY created_at DESC, order_id DESC LIMIT 1",
            (norm[-10:],),
        ).fetchone()
    if not r:
        return None
    order = _row(r)
    return {"retailer_name": order["retailer_name"], "retailer_phone": order["retailer_phone"], "latest_order": order}


def get_order_by_id(order_id: str) -> Optional[dict]:
    order_id = re.sub(r"\D", "", order_id or "")
    if not order_id:
        return None
    with db.get_conn() as conn:
        r = conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
    return _row(r) if r else None


def list_orders() -> list[dict]:
    with db.get_conn() as conn:
        rows = conn.execute("SELECT * FROM orders ORDER BY order_id").fetchall()
    return [_row(r) for r in rows]


def _validate(fields: dict, creating: bool) -> dict:
    clean = {}
    for k, v in fields.items():
        if k not in EDITABLE_FIELDS and not (creating and k == "order_id"):
            continue
        clean[k] = v
    if "status" in clean and clean["status"] not in STATUSES:
        raise OrderValidationError(f"status must be one of {STATUSES}")
    if "hub_city" in clean and clean["hub_city"] not in HUBS:
        raise OrderValidationError(f"hub_city must be one of {HUBS}")
    if "retailer_phone" in clean:
        norm = normalize_phone(clean["retailer_phone"])
        if not norm:
            raise OrderValidationError("retailer_phone must contain a 10-digit Indian mobile number")
        clean["retailer_phone"] = norm
    if "distributor_open" in clean:
        clean["distributor_open"] = 1 if clean["distributor_open"] in (True, 1, "1", "true", "True") else 0
    if "amount_inr" in clean:
        try:
            clean["amount_inr"] = int(clean["amount_inr"] or 0)
        except (TypeError, ValueError):
            raise OrderValidationError("amount_inr must be a whole number")
    for k in ("eta", "retailer_name", "next_delivery_date", "items_summary", "tracking_number"):
        if k in clean:
            clean[k] = str(clean[k] or "").strip()[:120]
    if "eta" in clean and not clean["eta"]:
        raise OrderValidationError("eta cannot be empty")
    if "retailer_name" in clean and not clean["retailer_name"]:
        raise OrderValidationError("retailer_name cannot be empty")
    return clean


def create_order(fields: dict) -> dict:
    order_id = str(fields.get("order_id", "")).strip()
    if not re.fullmatch(r"\d{4}", order_id):
        raise OrderValidationError("order_id must be exactly 4 digits")
    if get_order_by_id(order_id):
        raise OrderValidationError(f"order {order_id} already exists")
    data = {"status": "confirmed", "hub_city": "Hyderabad", "eta": "Tomorrow", "distributor_open": 1,
            "next_delivery_date": "", "items_summary": "", "amount_inr": 0}
    data.update(fields)
    for req in ("retailer_name", "retailer_phone"):
        if not str(data.get(req, "")).strip():
            raise OrderValidationError(f"{req} is required")
    clean = _validate(data, creating=True)
    clean["order_id"] = order_id
    hub_code = {"Hyderabad": "HYD", "Secunderabad": "SEC", "Vijayawada": "VJA"}[clean["hub_city"]]
    clean.setdefault("tracking_number", f"QWP-{hub_code}-{order_id}")
    if not clean["tracking_number"]:
        clean["tracking_number"] = f"QWP-{hub_code}-{order_id}"
    clean["test_scenario"] = "Added from Ops dashboard"
    ts = db.now_iso()
    clean["created_at"] = clean["updated_at"] = ts
    cols = ", ".join(clean.keys())
    with db.get_conn() as conn:
        conn.execute(f"INSERT INTO orders ({cols}) VALUES ({', '.join('?' * len(clean))})", tuple(clean.values()))
    return get_order_by_id(order_id)


def update_order(order_id: str, fields: dict) -> Optional[dict]:
    if not get_order_by_id(order_id):
        return None
    clean = _validate(fields, creating=False)
    if clean:
        clean["updated_at"] = db.now_iso()
        sets = ", ".join(f"{k} = ?" for k in clean)
        with db.get_conn() as conn:
            conn.execute(f"UPDATE orders SET {sets} WHERE order_id = ?", (*clean.values(), order_id))
    return get_order_by_id(order_id)


def reset_sample_orders() -> list[dict]:
    with db.get_conn() as conn:
        db.seed_orders(conn)
    return list_orders()
