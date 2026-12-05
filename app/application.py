from __future__ import annotations
import json
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from .database import connect, initialize_database, reset_database
from .signatures import verify_payload

WEBHOOK_SECRET = "whsec_local_prototype_only"
SUPPORTED_EVENTS = {
    "payment_intent.succeeded", "payment_intent.payment_failed",
    "payment_intent.canceled", "charge.refunded",
    "charge.dispute.created", "charge.dispute.closed",
}

def create_app(mode: str = "fixed", db_path: str = "./runtime_app.db",
               enable_test_endpoints: bool = False) -> FastAPI:
    if mode not in {"faulty", "fixed"}:
        raise ValueError("mode must be 'faulty' or 'fixed'")
    initialize_database(db_path)
    app = FastAPI(title=f"Runtime verifier target ({mode})")
    app.state.mode = mode
    app.state.db_path = db_path

    @app.get("/health")
    def health():
        return {"status": "ok", "mode": mode}

    if enable_test_endpoints:
        @app.post("/__test__/reset")
        def reset():
            reset_database(db_path)
            return {"reset": True}

    @app.get("/orders/{order_id}")
    def get_order(order_id: str):
        with connect(db_path) as conn:
            row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
            if row is None:
                raise HTTPException(404, "order not found")
            action_count = conn.execute(
                "SELECT COUNT(*) AS n FROM fulfillment_actions WHERE order_id=?",
                (order_id,),
            ).fetchone()["n"]
            return {
                "id": row["id"],
                "payment_intent_id": row["payment_intent_id"],
                "amount": row["amount"],
                "amount_refunded": row["amount_refunded"],
                "amount_remaining": row["amount"] - row["amount_refunded"],
                "status": row["status"],
                "dispute_status": row["dispute_status"],
                "fulfillment_count": row["fulfillment_count"],
                "fulfillment_actions": action_count,
            }

    @app.get("/events")
    def get_events():
        with connect(db_path) as conn:
            rows = conn.execute(
                "SELECT sequence,event_id,event_type,outcome,created_at FROM event_log ORDER BY sequence"
            ).fetchall()
            return {"events": [dict(row) for row in rows]}

    @app.post("/webhook")
    async def webhook(request: Request, x_prototype_signature: str = Header(default="")):
        raw = await request.body()
        if not verify_payload(raw, x_prototype_signature, WEBHOOK_SECRET):
            raise HTTPException(400, "invalid prototype signature")
        try:
            event = json.loads(raw)
            event_id = event["id"]
            event_type = event["type"]
            obj = event["data"]["object"]
            payment_intent_id = obj.get("payment_intent") or obj.get("id")
        except (ValueError, KeyError, TypeError, AttributeError):
            raise HTTPException(400, "malformed event")
        if not isinstance(event_id, str) or not isinstance(event_type, str):
            raise HTTPException(400, "event id and type must be strings")
        if event_type not in SUPPORTED_EVENTS:
            return {"received": True, "ignored": f"unsupported event type: {event_type}"}

        with connect(db_path) as conn:
            order = conn.execute(
                "SELECT * FROM orders WHERE payment_intent_id=?", (payment_intent_id,)
            ).fetchone()
            if order is None:
                return {"received": True, "ignored": "unknown payment"}
            inserted = conn.execute(
                "INSERT OR IGNORE INTO processed_events(event_id,event_type) VALUES(?,?)",
                (event_id, event_type),
            ).rowcount
            if not inserted:
                conn.execute(
                    "INSERT INTO event_log(event_id,event_type,outcome) VALUES(?,?,?)",
                    (event_id, event_type, "duplicate_event_id"),
                )
                return {"received": True, "duplicate": True}
            oid = order["id"]
            status = order["status"]
            outcome = "processed"

            if event_type == "payment_intent.succeeded":
                if mode == "faulty":
                    conn.execute("UPDATE orders SET status='paid' WHERE id=?", (oid,))
                    conn.execute("UPDATE orders SET fulfillment_count=fulfillment_count+1 WHERE id=?", (oid,))
                    conn.execute("INSERT INTO fulfillment_actions(order_id,action_key) VALUES(?,?)",
                                 (oid, f"fulfill:{oid}:{event_id}"))
                    outcome = "unsafe_success_applied"
                elif status in {"pending", "processing", "failed"}:
                    conn.execute("UPDATE orders SET status='paid' WHERE id=?", (oid,))
                    created = conn.execute(
                        "INSERT OR IGNORE INTO fulfillment_actions(order_id,action_key) VALUES(?,?)",
                        (oid, f"fulfill:{oid}"),
                    ).rowcount
                    if created:
                        conn.execute("UPDATE orders SET fulfillment_count=fulfillment_count+1 WHERE id=?", (oid,))
                    outcome = "paid_and_fulfilled" if created else "paid_already_fulfilled"
                else:
                    outcome = f"stale_success_ignored_from_{status}"

            elif event_type == "payment_intent.payment_failed":
                if status == "pending":
                    conn.execute("UPDATE orders SET status='failed' WHERE id=?", (oid,))
                outcome = "payment_failed_recorded"

            elif event_type == "payment_intent.canceled":
                if status == "pending":
                    conn.execute("UPDATE orders SET status='canceled' WHERE id=?", (oid,))
                outcome = "cancellation_applied" if status == "pending" else f"cancellation_ignored_from_{status}"

            elif event_type == "charge.refunded":
                refunded = obj.get("amount_refunded")
                if refunded is None:
                    refunded = obj.get("amount") if obj.get("refunded") else None
                if not isinstance(refunded, int) or refunded < 0:
                    raise HTTPException(400, "refund event requires non-negative integer amount_refunded")
                total = min(order["amount"], max(order["amount_refunded"], refunded))
                new_status = "refunded" if total >= order["amount"] else "partially_refunded"
                conn.execute(
                    "UPDATE orders SET amount_refunded=?,status=? WHERE id=?",
                    (total, new_status, oid),
                )
                outcome = f"{new_status}:{total}"

            elif event_type == "charge.dispute.created":
                conn.execute("UPDATE orders SET dispute_status='open',status='disputed' WHERE id=?", (oid,))
                outcome = "dispute_opened"

            elif event_type == "charge.dispute.closed":
                dispute_status = obj.get("status", "won")
                if dispute_status not in {"won", "lost"}:
                    raise HTTPException(400, "dispute close status must be won or lost")
                if dispute_status == "won":
                    restored = "refunded" if order["amount_refunded"] >= order["amount"] else (
                        "partially_refunded" if order["amount_refunded"] else "paid"
                    )
                else:
                    restored = "lost_dispute"
                conn.execute(
                    "UPDATE orders SET dispute_status=?,status=? WHERE id=?",
                    (dispute_status, restored, oid),
                )
                outcome = f"dispute_closed_{dispute_status}"

            conn.execute(
                "INSERT INTO event_log(event_id,event_type,outcome) VALUES(?,?,?)",
                (event_id, event_type, outcome),
            )
        return JSONResponse({"received": True, "processed": True, "outcome": outcome})

    return app
