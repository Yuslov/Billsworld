import os, json, requests

# Bills World wallet storage - DO NOT DELETE THIS FILE
# Balances live in Upstash, separate from bot code updates.
# Never change DB_KEY or environment names below.

UPSTASH_URL = os.environ["UPSTASH_REDIS_REST_URL"].rstrip("/")
UPSTASH_TOKEN = os.environ["UPSTASH_REDIS_REST_TOKEN"]
DB_KEY = "billsworld:db:v1"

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
        d.setdefault("used", [])
        d.setdefault("pending", {})
        return d
    return {"bal": {}, "used": [], "pending": {}}

try:
    DB = _load()
    DB_OK = True
    print("Upstash DB load ok: True", flush=True)
except Exception as e:
    DB = {"bal": {}, "used": [], "pending": {}}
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
