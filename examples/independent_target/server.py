"""Independent target: intentionally different API/schema from the bundled demo."""
import os, json, sqlite3, hmac, hashlib
from fastapi import FastAPI, Request, Header, HTTPException

DB = os.getenv("INDEPENDENT_DB", "./independent.db")
SECRET = "independent_test_secret"

def db():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS merchant_orders
        (order_key TEXT PRIMARY KEY, intent_key TEXT, payment_state TEXT, shipped INTEGER DEFAULT 0)""")
    c.execute("""CREATE TABLE IF NOT EXISTS seen (event_key TEXT PRIMARY KEY)""")
    c.execute("INSERT OR IGNORE INTO merchant_orders(order_key,intent_key,payment_state) VALUES('order_123','pi_123','awaiting')")
    c.commit()
    return c

app = FastAPI(title="Independent merchant target")

@app.get("/status")
def status():
    c = db()
    c.close()
    return {"healthy": True}

@app.post("/test/clear")
def clear():
    c = db()
    c.execute("DELETE FROM seen")
    c.execute("UPDATE merchant_orders SET payment_state='awaiting', shipped=0 WHERE order_key='order_123'")
    c.commit(); c.close()
    return {"cleared": True}

@app.post("/hooks/payment")
async def hook(request: Request, x_merchant_sig: str = Header(default="")):
    raw = await request.body()
    expected = hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, x_merchant_sig):
        raise HTTPException(400, "bad signature")
    event = json.loads(raw)
    c = db()
    inserted = c.execute("INSERT OR IGNORE INTO seen(event_key) VALUES(?)", (event["id"],)).rowcount
    if inserted:
        row = c.execute("SELECT * FROM merchant_orders WHERE intent_key='pi_123'").fetchone()
        if event["type"] == "payment_intent.succeeded" and row["payment_state"] == "awaiting":
            c.execute("UPDATE merchant_orders SET payment_state='paid',shipped=1 WHERE order_key='order_123'")
    c.commit(); c.close()
    return {"accepted": True, "duplicate": not bool(inserted)}

@app.get("/merchant/orders/{order_id}")
def order(order_id: str):
    c = db()
    row = c.execute("SELECT * FROM merchant_orders WHERE order_key=?", (order_id,)).fetchone()
    c.close()
    if row is None: raise HTTPException(404, "missing")
    return {"result":{"payment":{"state":row["payment_state"]},"shipping":{"dispatches":row["shipped"]}}}
