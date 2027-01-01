import os, time, uuid, hashlib, requests
from wallet import DB, save, pin_bal, add_pin_balance

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
OWNER_ID = os.environ.get("OWNER_ID", "")
TG = "https://api.telegram.org/bot" + BOT_TOKEN
NETWORKS = {"01": "MTN", "02": "Glo", "03": "9mobile", "04": "AIRTEL"}
AMOUNTS = (50, 100, 200, 500, 1000)
FEE = 10

def send(chat, text, buttons=None):
    d = {"chat_id": chat, "text": text, "disable_web_page_preview": True}
    if buttons:
        d["reply_markup"] = {"inline_keyboard": buttons}
    try:
        requests.post(TG + "/sendMessage", json=d, timeout=15)
    except Exception:
        pass

def pin_hash(network, pin):
    return hashlib.sha256((network + ":" + pin).encode()).hexdigest()

def submit_pin(uid, network, amount, pin):
    uid = str(uid)
    network = str(network)
    pin = str(pin or "").strip().replace(" ", "").replace("-", "")
    try:
        amount = int(amount)
    except Exception:
        amount = 0
    if not OWNER_ID:
        return {"error": "PIN top-up is not ready yet. Try again later."}
    if network not in NETWORKS:
        return {"error": "Choose network"}
    if amount not in AMOUNTS:
        return {"error": "Choose PIN amount: 50, 100, 200, 500 or 1000"}
    if not (pin.isdigit() and 12 <= len(pin) <= 20):
        return {"error": "Enter correct recharge PIN numbers only"}
    h = pin_hash(network, pin)
    used = DB.setdefault("used_pin_hashes", [])
    topups = DB.setdefault("pin_topups", {})
    if h in used:
        return {"error": "This PIN was already submitted before. It cannot be used again."}
    for item in topups.values():
        if item.get("hash") == h and item.get("status") in ("pending", "approved", "rejected"):
            return {"error": "This PIN was already submitted before. It cannot be used again."}
    tid = uuid.uuid4().hex[:12]
    credit = amount - FEE
    topups[tid] = {
        "uid": uid,
        "network": network,
        "amount": amount,
        "credit": credit,
        "pin": pin,
        "hash": h,
        "status": "pending",
        "time": int(time.time()),
    }
    save()
    buttons = [[
        {"text": "Approve", "callback_data": "pintopok:" + tid},
        {"text": "Reject", "callback_data": "pintopno:" + tid},
    ]]
    send(
        OWNER_ID,
        "Bills World PIN Top-Up\n\n"
        "Network: " + NETWORKS[network] + "\n"
        "Amount: NGN {:,}\n".format(amount) +
        "PIN: " + pin + "\n"
        "Customer ID: " + uid + "\n\n"
        "Load PIN on your line first.\n"
        "If it loads, tap Approve. Customer gets NGN {:,} PIN Balance.\n".format(credit) +
        "If fake or used, tap Reject.",
        buttons,
    )
    return {"message": "PIN received. Waiting for confirmation.\n\nIf PIN is correct, NGN {:,} will enter your PIN Balance.\nPIN Balance is for Buy Airtime and Buy Data only.".format(credit)}

def approve_pin(owner_uid, tid):
    if str(owner_uid) != str(OWNER_ID):
        return "Only owner can approve."
    topups = DB.setdefault("pin_topups", {})
    item = topups.get(tid)
    if not item:
        return "PIN top-up not found."
    if item.get("status") != "pending":
        return "Already " + str(item.get("status")) + "."
    item["status"] = "approved"
    item.pop("pin", None)
    used = DB.setdefault("used_pin_hashes", [])
    if item["hash"] not in used:
        used.append(item["hash"])
    save()
    add_pin_balance(item["uid"], item["credit"])
    send(
        item["uid"],
        "Bills World\nPIN top-up successful.\n\n"
        "Added: NGN {:,} PIN Balance\n".format(item["credit"]) +
        "PIN Balance: NGN {:,}\n\n".format(pin_bal(item["uid"])) +
        "Use it for Buy Airtime and Buy Data.",
    )
    return "Approved. Customer credited NGN {:,} PIN Balance.".format(item["credit"])

def reject_pin(owner_uid, tid):
    if str(owner_uid) != str(OWNER_ID):
        return "Only owner can reject."
    topups = DB.setdefault("pin_topups", {})
    item = topups.get(tid)
    if not item:
        return "PIN top-up not found."
    if item.get("status") != "pending":
        return "Already " + str(item.get("status")) + "."
    item["status"] = "rejected"
    item.pop("pin", None)
    used = DB.setdefault("used_pin_hashes", [])
    if item["hash"] not in used:
        used.append(item["hash"])
    save()
    send(
        item["uid"],
        "Bills World\nPIN top-up failed.\n\n"
        "PIN was invalid, already used, or amount was wrong.\n"
        "No balance was added.",
    )
    return "Rejected. Customer was not credited."
