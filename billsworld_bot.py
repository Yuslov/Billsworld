import os, math, time, uuid, threading, requests
from http.server import BaseHTTPRequestHandler, HTTPServer
from wallet import DB, DB_OK, save, bal, add_balance, deduct_balance

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
VTU_USER_ID = os.environ.get("VTU_USER_ID", "")
VTU_API_KEY = os.environ.get("VTU_API_KEY", "")
PAYSTACK_SECRET = os.environ.get("PAYSTACK_SECRET", "")
OWNER_RESTORE_CODE = os.environ.get("OWNER_RESTORE_CODE", "")
TG = f"https://api.telegram.org/bot{BOT_TOKEN}"
CK = "https://www.nellobytesystems.com"
NETWORKS = {"01": "MTN", "02": "Glo", "03": "9mobile", "04": "Airtel"}
state = {}
cache = {"t": 0, "plans": []}

def send(chat, text, buttons=None):
    data = {"chat_id": chat, "text": text}
    if buttons:
        data["reply_markup"] = {"inline_keyboard": buttons}
    requests.post(f"{TG}/sendMessage", json=data, timeout=15)

def edit(chat, message_id, text, buttons=None):
    # Edit same message so Buy button does not bring list again
    data = {"chat_id": chat, "message_id": message_id, "text": text}
    if buttons:
        data["reply_markup"] = {"inline_keyboard": buttons}
    r = requests.post(f"{TG}/editMessageText", json=data, timeout=15)
    if not r.ok:
        send(chat, text, buttons)

def menu_buttons():
    return [
        [{"text": "💰 Top Up Wallet", "callback_data": "topup"}],
        [{"text": "📱 Buy Airtime", "callback_data": "airtime"}],
        [{"text": "🌐 Buy Data", "callback_data": "data"}],
        [{"text": "💳 My Balance", "callback_data": "balance"}],
    ]

def menu(chat, uid):
    if not DB_OK:
        send(chat, "Wallet temporarily unavailable. Try again shortly.")
        return
    send(chat, f"Bills World\nWallet balance: ₦{bal(uid):,}\n\nChoose service:", menu_buttons())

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
                found.append({"network": str(obj.get(netk, network)) if netk else network,
                              "code": str(obj[ck]), "name": str(obj[nk]),
                              "cost": cost, "price": selling_price(cost)})
            except Exception:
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
    names = {"01": ["01", "1", "mtn"], "02": ["02", "2", "glo"],
             "03": ["03", "3", "9mobile", "etisalat", "t2"], "04": ["04", "4", "airtel"]}
    return any(x == n or x in n for x in names[code])

def ck_buy(endpoint, params):
    params.update({"UserID": VTU_USER_ID, "APIKey": VTU_API_KEY,
                   "RequestID": uuid.uuid4().hex[:20],
                   "CallBackURL": "https://example.com/callback"})
    r = requests.get(f"{CK}/{endpoint}", params=params, timeout=30)
    return r.json()

def delivered(result):
    s = str(result).upper()
    return "ORDER_COMPLETED" in s or "ORDER_RECEIVED" in s

def handle_callback(cb):
    uid = str(cb["from"]["id"])
    chat = cb["message"]["chat"]["id"]
    mid = cb["message"]["message_id"]
    data = cb["data"]
    requests.post(f"{TG}/answerCallbackQuery", json={"callback_query_id": cb["id"]}, timeout=10)
    if not DB_OK:
        edit(chat, mid, "Wallet temporarily unavailable. Try again shortly.")
        return
    if data == "balance":
        edit(chat, mid, f"Bills World\nWallet balance: ₦{bal(uid):,}\n\nChoose service:", menu_buttons())
    elif data == "menu":
        state.pop(uid, None)
        edit(chat, mid, f"Bills World\nWallet balance: ₦{bal(uid):,}\n\nChoose service:", menu_buttons())
    elif data == "topup":
        state[uid] = {"step": "topup_amount"}
        edit(chat, mid, "Enter top-up amount in Naira. Example: 500",
             [[{"text": "⬅ Back", "callback_data": "menu"}]])
    elif data == "airtime":
        buttons = [[{"text": name, "callback_data": f"airnet:{code}"}] for code, name in NETWORKS.items()]
        buttons.append([{"text": "⬅ Back", "callback_data": "menu"}])
        edit(chat, mid, "Choose airtime network:", buttons)
    elif data.startswith("airnet:"):
        state[uid] = {"step": "airtime_phone", "network": data.split(":")[1]}
        edit(chat, mid, "Enter phone number for airtime. Example: 08012345678",
             [[{"text": "⬅ Back", "callback_data": "airtime"}]])
    elif data == "data":
        buttons = [[{"text": name, "callback_data": f"datanet:{code}"}] for code, name in NETWORKS.items()]
        buttons.append([{"text": "⬅ Back", "callback_data": "menu"}])
        edit(chat, mid, "Choose data network:", buttons)
    elif data.startswith("datanet:"):
        code = data.split(":")[1]
        try:
            plans = [p for p in get_plans() if plan_matches(p, code)][:30]
        except Exception:
            plans = []
        if not plans:
            edit(chat, mid, "No data plans returned from API right now. Try again in 5 minutes.",
                 [[{"text": "⬅ Back", "callback_data": "data"}]])
            return
        buttons = [[{"text": f'{p["name"][:45]} - ₦{p["price"]:,}',
                     "callback_data": f'plan:{code}:{p["code"]}:{p["price"]}'}] for p in plans]
        buttons.append([{"text": "⬅ Back", "callback_data": "data"}])
        edit(chat, mid, f"Choose {NETWORKS[code]} data plan. Prices update automatically:", buttons)
    elif data.startswith("plan:"):
        _, code, plan_code, price = data.split(":")
        fresh = [p for p in get_plans(force=True) if plan_matches(p, code) and p["code"] == plan_code]
        if not fresh:
            edit(chat, mid, "This plan is no longer available.",
                 [[{"text": "⬅ Back", "callback_data": "data"}]])
            return
        p = fresh[0]
        if p["price"] != int(price):
            edit(chat, mid, f'Price changed automatically.\n{p["name"]}\nNew price: ₦{p["price"]:,}',
                 [[{"text": "⬅ Back", "callback_data": "data"}]])
            return
        state[uid] = {"step": "data_phone", "network": code, "plan": plan_code,
                      "price": p["price"], "name": p["name"]}
        edit(chat, mid, f'{p["name"]} - ₦{p["price"]:,}\nEnter phone number for data:',
             [[{"text": "⬅ Back", "callback_data": "data"}]])
    elif data.startswith("verify:"):
        ref = data.split(":", 1)[1]
        if ref in DB["used"]:
            edit(chat, mid, f"This payment was already credited.\nWallet balance: ₦{bal(uid):,}", menu_buttons())
            return
        pending = DB["pending"].get(ref)
        if not pending or str(pending.get("uid")) != uid:
            edit(chat, mid, "Top-up not found. Start top-up again.", menu_buttons())
            return
        r = requests.get(f"https://api.paystack.co/transaction/verify/{ref}",
                         headers={"Authorization": f"Bearer {PAYSTACK_SECRET}"}, timeout=20).json()
        d = r.get("data", {})
        if d.get("status") == "success" and int(d.get("amount", 0)) >= int(pending["amt"]) * 100:
            DB["used"].append(ref)
            DB["pending"].pop(ref, None)
            save()
            add_balance(uid, int(pending["amt"]))
            edit(chat, mid, f'Top-up successful: ₦{int(pending["amt"]):,}\nWallet balance: ₦{bal(uid):,}',
                 menu_buttons())
        else:
            edit(chat, mid, "Payment not confirmed yet. Pay first, then tap verify again.",
                 [[{"text": "✅ I Have Paid, Verify", "callback_data": f"verify:{ref}"}],
                  [{"text": "⬅ Menu", "callback_data": "menu"}]])

def handle_message(msg):
    uid = str(msg["from"]["id"])
    chat = msg["chat"]["id"]
    text = msg.get("text", "").strip()
    if not DB_OK:
        send(chat, "Wallet temporarily unavailable. Try again shortly.")
        return
    if text.startswith("/restore100 "):
        code = text.split(" ", 1)[1].strip()
        if not OWNER_RESTORE_CODE or code != OWNER_RESTORE_CODE:
            send(chat, "Wrong code.")
            return
        if "RESTORE_YUSUF_100_2026_12_30" in DB["used"]:
            send(chat, f"Already restored. Wallet balance: ₦{bal(uid):,}")
            return
        DB["used"].append("RESTORE_YUSUF_100_2026_12_30")
        save()
        add_balance(uid, 100)
        send(chat, f"Restored ₦100. Wallet balance: ₦{bal(uid):,}")
        menu(chat, uid)
        return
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
        DB["pending"][ref] = {"uid": uid, "amt": amount}
        save()
        r = requests.post("https://api.paystack.co/transaction/initialize",
                          headers={"Authorization": f"Bearer {PAYSTACK_SECRET}"},
                          json={"email": f"{uid}@billsworld.example.com",
                                "amount": amount * 100, "reference": ref}, timeout=20).json()
        url = r.get("data", {}).get("authorization_url")
        if not url:
            DB["pending"].pop(ref, None)
            save()
            send(chat, "Top-up link failed. Try again.")
            return
        state.pop(uid, None)
        send(chat, f"Pay ₦{amount:,} here:\n{url}\n\nAfter payment, tap verify:",
             [[{"text": "✅ I Have Paid, Verify", "callback_data": f"verify:{ref}"}]])
    elif st.get("step") == "airtime_phone":
        if not (text.isdigit() and len(text) == 11):
            send(chat, "Enter correct 11-digit phone number.")
            return
        state[uid] = {"step": "airtime_amount", "network": st["network"], "phone": text}
        send(chat, "Enter airtime amount. Minimum ₦50. Example: 100\nYou pay amount + 20%. Example ₦100 airtime = ₦120 from wallet.")
    elif st.get("step") == "airtime_amount":
        if not text.isdigit() or int(text) < 50:
            send(chat, "Enter amount from ₦50 upward.")
            return
        amount = int(text)
        charge = int(round(amount * 1.20))
        if bal(uid) < charge:
            send(chat, f"Insufficient balance. Need ₦{charge:,}. Your balance is ₦{bal(uid):,}. Top up first.")
            menu(chat, uid)
            return
        result = ck_buy("APIAirtimeV1.asp", {"MobileNetwork": st["network"],
                                             "Amount": amount, "MobileNumber": st["phone"]})
        state.pop(uid, None)
        if delivered(result):
            deduct_balance(uid, charge)
            send(chat, f"Delivered: {NETWORKS[st['network']]} ₦{amount:,} airtime to {st['phone']}\nCharged: ₦{charge:,}\nBalance left: ₦{bal(uid):,}")
        else:
            send(chat, "Delivery failed. Your balance was not charged.")
        menu(chat, uid)
    elif st.get("step") == "data_phone":
        if not (text.isdigit() and len(text) == 11):
            send(chat, "Enter correct 11-digit phone number.")
            return
        price = int(st["price"])
        if bal(uid) < price:
            send(chat, f"Insufficient balance. Price is ₦{price:,}. Your balance is ₦{bal(uid):,}.")
            menu(chat, uid)
            return
        fresh = [p for p in get_plans(force=True) if plan_matches(p, st["network"]) and p["code"] == st["plan"]]
        if not fresh or fresh[0]["price"] != price:
            send(chat, "Price changed automatically. Open Buy Data again to see new price.")
            state.pop(uid, None)
            menu(chat, uid)
            return
        result = ck_buy("APIDatabundleV1.asp", {"MobileNetwork": st["network"],
                                                "DataPlan": st["plan"], "MobileNumber": text})
        state.pop(uid, None)
        if delivered(result):
            deduct_balance(uid, price)
            send(chat, f"Delivered: {st['name']} to {text}\nCharged: ₦{price:,}\nBalance left: ₦{bal(uid):,}")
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
            print("poll error", type(e).__name__, flush=True)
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
