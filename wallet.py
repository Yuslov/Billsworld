import os, json, time, requests

# Bills World wallet storage - DO NOT DELETE THIS FILE
# Balances live in Upstash, separate from bot code updates.
# Never change DB_KEY or environment names below.

UPSTASH_URL = os.environ["UPSTASH_REDIS_REST_URL"].rstrip("/")
UPSTASH_TOKEN = os.environ["UPSTASH_REDIS_REST_TOKEN"]
DB_KEY = "billsworld:db:test"

def _redis(*args):
    r = requests.post(
        UPSTASH_URL,
        json=list(args),
        headers={"Authorization": f"Bearer {UPSTASH_TOKEN}"},
        timeout=30,
    )
    r.raise_for_status()
    return r.json().get("result")

def _load():
    raw = _redis("GET", DB_KEY)
    if raw:
        d = json.loads(raw)
        d.setdefault("bal", {})
        d.setdefault("pin_bal", {})
        d.setdefault("used", [])
        d.setdefault("pending", {})
        d.setdefault("history", {})
        return d
    return {"bal": {}, "pin_bal": {}, "used": [], "pending": {}, "history": {}}

try:
    DB = _load()
    DB_OK = True
    print("Upstash DB load ok: True", flush=True)
except Exception as e:
    DB = {"bal": {}, "pin_bal": {}, "used": [], "pending": {}}
    DB_OK = False
    print("Upstash DB load ok: False", type(e).__name__, flush=True)

def save():
    if not DB_OK:
        raise RuntimeError("Upstash not loaded - refusing to overwrite balances")
    _redis("SET", DB_KEY, json.dumps(DB))

def bal(uid):
    return DB["bal"].get(str(uid), 0)

def add_balance(uid, amount):
    DB["bal"][str(uid)] = bal(uid) + int(amount)
    save()
    return bal(uid)

def deduct_balance(uid, amount):
    if bal(uid) < int(amount):
        return False
    DB["bal"][str(uid)] = bal(uid) - int(amount)
    save()
    return True

def pin_bal(uid):
    return DB.setdefault("pin_bal", {}).get(str(uid), 0)

def add_pin_balance(uid, amount):
    DB.setdefault("pin_bal", {})[str(uid)] = pin_bal(uid) + int(amount)
    save()
    return pin_bal(uid)

def total_bal(uid):
    return bal(uid) + pin_bal(uid)

def deduct_spend(uid, amount):
    amount = int(amount)
    if total_bal(uid) < amount:
        return None
    from_pin = min(pin_bal(uid), amount)
    from_main = amount - from_pin
    if from_pin:
        DB.setdefault("pin_bal", {})[str(uid)] = pin_bal(uid) - from_pin
    if from_main:
        DB["bal"][str(uid)] = bal(uid) - from_main
    save()
    return {"from_pin": from_pin, "from_main": from_main}

def refund_spend(uid, split):
    if not split:
        return
    if split.get("from_pin"):
        DB.setdefault("pin_bal", {})[str(uid)] = pin_bal(uid) + int(split["from_pin"])
    if split.get("from_main"):
        DB["bal"][str(uid)] = bal(uid) + int(split["from_main"])
    save()

def add_history(uid, kind, detail, amount):
    # Never store full recharge PIN in history.
    item = {
        "time": int(time.time()),
        "kind": str(kind),
        "detail": str(detail)[:160],
        "amount": int(amount),
        "balance": bal(uid),
    }
    rows = DB.setdefault("history", {}).setdefault(str(uid), [])
    rows.insert(0, item)
    del rows[50:]
    save()
    return item

def get_history(uid):
    return DB.setdefault("history", {}).get(str(uid), [])[:20]
