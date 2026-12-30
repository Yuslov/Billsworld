import os, math, time, uuid, threading, requests
from http.server import BaseHTTPRequestHandler, HTTPServer

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
VTU_USER_ID = os.environ.get("VTU_USER_ID", "")
VTU_API_KEY = os.environ.get("VTU_API_KEY", "")
PAYSTACK_SECRET = os.environ.get("PAYSTACK_SECRET", "")
UPSTASH_URL = os.environ.get("UPSTASH_REDIS_REST_URL", "").rstrip("/")
UPSTASH_TOKEN = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "")

TG = f"https://api.telegram.org/bot{BOT_TOKEN}"
CK = "https://www.nellobytesystems.com"
NETWORKS = {"01": "MTN", "02": "Glo", "03": "9mobile", "04": "Airtel"}
state = {}
cache = {"t": 0, "plans": []}

def redis(*cmd):
    r = requests.post(UPSTASH_URL, headers={"Authorization": f"Bearer {UPSTASH_TOKEN}"}, json=list(cmd), timeout=15)
    return r.json().get("result")

def balance(uid):
    return int(float(redis("GET", f"bw:bal:{uid}") or 0))

def set_balance(uid, amount):
    redis("SET", f"bw:bal:{uid}", int(amount))

def send(chat, text, buttons=None):
    data = {"chat_id": chat, "text": text}
    if buttons:
        data["reply_markup"] = {"inline_keyboard": buttons}
    requests.post(f"{TG}/sendMessage", json=data, timeout=15)

def menu(chat, uid):
    send(chat, f"Bills World\nWallet balance: ₦{balance(uid):,}\n\nChoose service:", [
        [{"text": "💰 Top Up Wallet", "callback_data": "topup"}],
        [{"text": "📱 Buy Airtime", "callback_data": "airtime"}],
        [{"text": "🌐 Buy Data", "callback_data": "data"}],
        [{"text": "💳 My Balance", "callback_data": "balance"}],
    ])

def selling_price(cost):
    return int(math.ceil((float(cost) * 1.20) / 50.0) * 50)

def find_plans(obj, network=""):
    found = []
    if isinstance(obj, dict):
        keys = {str(k).lower(): k for k in obj}
        pk = next((keys[k] for k in keys if "price" in k or k in ("amount", "cost")), None)
        ck = next((keys[k] for k in keys if "product_code" in k or k in ("code", "dataplan", "plan_code", "id")), None)
        nk = next((keys[k] for k in keys if "product_name" in k or k in ("name", "plan", "description", "title")), None)
        netk = next((keys[k] for k in keys if "network" in k), None)
        if pk and ck and nk:
            try:
                cost = float(str(obj[pk]).replace(",", "").replace("₦", ""))
                found.append({
                    "network": str(obj.get(netk, network)) if netk else network,
                    "code": str(obj[ck]),
                    "name": str(obj[nk]),
                    "cost": cost,
                    "price": selling_price(cost)
                })
            except:
                pass
        for k, v in obj.items():
            found += find_plans(v, str(k))
    elif isinstance(obj, list):
        for x in obj:
            found += find_plans(x, network)
    return found

def get_plans(force=False):
    if not force and time.time() - cache["t"] < 300 and cache["plans"]:
        return cache["plans"]
    r = requests.get(f"{CK}/APIDatabundlePlansV3.asp", params={"UserID": VTU_USER_ID}, timeout=20)
    plans = find_plans(r.json())
    unique = {}
    for p in plans:
        key = (p["network"].lower(), p["code"])
        if key not in unique or p["cost"] < unique[key]["cost"]:
            unique[key] = p
    cache["plans"] = sorted(unique.values(), key=lambda x: x["price"])
    cache["t"] = time.time()
    return cache["plans"]

def plan_matches(plan, code):
    n = plan["network"].lower()
    names = {
        "01": ["01", "1", "mtn"],
        "02": ["02", "2", "glo"],
        "03": ["03", "3", "9mobile", "etisalat", "t2"],
        "04": ["04", "4", "airtel"]
    }
    return any(x == n or x in n for x in names[code])

def ck_buy(endpoint, params):
    params.update({
        "UserID": VTU_USER_ID,
        "APIKey": VTU_API_KEY,
        "RequestID": uuid.uuid4().hex[:20],
        "CallBackURL": "https://example.com/callback"
    })
    r = requests.get(f"{CK}/{endpoint}", params=params, timeout=30)
    return r.json()

def delivered(result):
    s = str(result).upper()
    return "ORDER_COMPLETED" in s or "ORDER_RECEIVED" in s

def handle_callback(cb):
    uid = str(cb["from"]["id"])
    chat = cb["message"]["chat"]["id"]
    data = cb["data"]
    requests.post(f"{TG}/answerCallbackQuery", json={"callback_query_id": cb["id"]}, timeout=10)

    if data == "balance":
        menu(chat, uid)
    elif data == "topup":
        state[uid] = {"step": "topup_amount"}
        send(chat, "Enter top-up amount in Naira. Example: 500")
    elif data == "airtime":
        buttons = [[{"text": name, "callback_data": f"airnet:{code}"}] for code, name in NETWORKS.items()]
        send(chat, "Choose airtime network:", buttons)
    elif data.startswith("airnet:"):
        state[uid] = {"step": "airtime_phone", "network": data.split(":")[1]}
        send(chat, "Enter phone number for airtime. Example: 08012345678")
    elif data == "data":
        buttons = [[{"text": name, "callback_data": f"datanet:{code}"}] for code, name in NETWORKS.items()]
        send(chat, "Choose data network:", buttons)
    elif data.startswith("datanet:"):
        code = data.split(":")[1]
        plans = [p for p in get_plans() if plan_matches(p, code)][:30]
        if not plans:
            send(chat, "No data plans returned from API right now. Try again in 5 minutes.")
            return
        buttons = [[{
            "text": f'{p["name"][:45]} - ₦{p["price"]:,}',
            "callback_data": f'plan:{code}:{p["code"]}:{p["price"]}'
        }] for p in plans]
        send(chat, f"Choose {NETWORKS[code]} data plan. Prices update automatically:", buttons)
    elif data.startswith("plan:"):
        _, code, plan_code, price = data.split(":")
        fresh = [p for p in get_plans(force=True) if plan_matches(p, code) and p["code"] == plan_code]
        if not fresh:
            send(chat, "This plan is no longer available. Open Buy Data again.")
            return
        p = fresh[0]
        if p["price"] != int(price):
            send(chat, f'Price changed automatically.\n{p["name"]}\nNew price: ₦{p["price"]:,}\nOpen Buy Data again to confirm.')
            return
        state[uid] = {"step": "data_phone", "network": code, "plan": plan_code, "price": p["price"], "name": p["name"]}
        send(chat, f'{p["name"]} - ₦{p["price"]:,}\nEnter phone number for data:')
    elif data.startswith("verify:"):
        ref = data.split(":", 1)[1]
        if redis("GET", f"bw:paid:{ref}"):
            send(chat, "This payment was already credited.")
            menu(chat, uid)
            return
        r = requests.get(
            f"https://api.paystack.co/transaction/verify/{ref}",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET}"},
            timeout=20
        ).json()
        d = r.get("data", {})
        if d.get("status") == "success":
            amount = int(d["amount"]) // 100
            redis("SET", f"bw:paid:{ref}", "1")
            set_balance(uid, balance(uid) + amount)
            send(chat, f"Top-up successful: ₦{amount:,}")
        else:
            send(chat, "Payment not confirmed yet. Pay first, then tap verify again.")
        menu(chat, uid)

def handle_message(msg):
    uid = str(msg["from"]["id"])
    chat = msg["chat"]["id"]
    text = msg.get("text", "").strip()

    if text.startswith("/start"):
        state.pop(uid, None)
        menu(chat, uid)
        return

    st = state.get(uid, {})

    if st.get("step") == "topup_amount":
        if not text.isdigit() or int(text) < 100:
            send(chat, "Enter amount from ₦100 upward. Example: 500")
            return
        amount = int(text)
        ref = "BW" + uuid.uuid4().hex[:16]
        r = requests.post(
            "https://api.paystack.co/transaction/initialize",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET}"},
            json={"email": f"{uid}@billsworld.example.com", "amount": amount * 100, "reference": ref},
            timeout=20
        ).json()
        url = r.get("data", {}).get("authorization_url")
        if not url:
            send(chat, "Top-up link failed. Try again.")
            return
        state.pop(uid, None)
        send(chat, f"Pay ₦{amount:,} here:\n{url}\n\nAfter payment, tap verify:", [
            [{"text": "✅ I Have Paid, Verify", "callback_data": f"verify:{ref}"}]
        ])

    elif st.get("step") == "airtime_phone":
        if not (text.isdigit() and len(text) == 11):
            send(chat, "Enter correct 11-digit phone number.")
            return
        state[uid] = {"step": "airtime_amount", "network": st["network"], "phone": text}
        send(chat, "Enter airtime amount. Minimum ₦50. Example: 100")

    elif st.get("step") == "airtime_amount":
        if not text.isdigit() or int(text) < 50:
            send(chat, "Enter amount from ₦50 upward.")
            return
        amount = int(text)
        if balance(uid) < amount:
            send(chat, f"Insufficient balance. Your balance is ₦{balance(uid):,}. Top up first.")
            menu(chat, uid)
            return
        result = ck_buy("APIAirtimeV1.asp", {
            "MobileNetwork": st["network"],
            "Amount": amount,
            "MobileNumber": st["phone"]
        })
        state.pop(uid, None)
        if delivered(result):
            set_balance(uid, balance(uid) - amount)
            send(chat, f"Delivered: {NETWORKS[st['network']]} ₦{amount:,} airtime to {st['phone']}\nBalance left: ₦{balance(uid):,}")
        else:
            send(chat, "Delivery failed. Your balance was not charged.")
        menu(chat, uid)

    elif st.get("step") == "data_phone":
        if not (text.isdigit() and len(text) == 11):
            send(chat, "Enter correct 11-digit phone number.")
            return
        price = int(st["price"])
        if balance(uid) < price:
            send(chat, f"Insufficient balance. Price is ₦{price:,}. Your balance is ₦{balance(uid):,}.")
            menu(chat, uid)
            return
        fresh = [p for p in get_plans(force=True) if plan_matches(p, st["network"]) and p["code"] == st["plan"]]
        if not fresh or fresh[0]["price"] != price:
            send(chat, "Price changed automatically. Open Buy Data again to see new price.")
            state.pop(uid, None)
            menu(chat, uid)
            return
        result = ck_buy("APIDatabundleV1.asp", {
            "MobileNetwork": st["network"],
            "DataPlan": st["plan"],
            "MobileNumber": text
        })
        state.pop(uid, None)
        if delivered(result):
            set_balance(uid, balance(uid) - price)
            send(chat, f"Delivered: {st['name']} to {text}\nCharged: ₦{price:,}\nBalance left: ₦{balance(uid):,}")
        else:
            send(chat, "Data delivery failed. Your balance was not charged.")
        menu(chat, uid)
    else:
        menu(chat, uid)

def poll():
    offset = 0
    while True:
        try:
            r = requests.get(f"{TG}/getUpdates", params={"timeout": 30, "offset": offset}, timeout=40).json()
            for u in r.get("result", []):
                offset = u["update_id"] + 1
                if "callback_query" in u:
                    handle_callback(u["callback_query"])
                elif "message" in u:
                    handle_message(u["message"])
        except Exception as e:
            print("poll error", e, flush=True)
            time.sleep(5)

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bills World bot running")
    def log_message(self, *args):
        pass

if __name__ == "__main__":
    print("Bills World bot starting", flush=True)
    threading.Thread(target=poll, daemon=True).start()
    HTTPServer(("0.0.0.0", int(os.environ.get("PORT", 10000))), Handler).serve_forever()
