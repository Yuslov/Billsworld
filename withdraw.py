import os, uuid, requests
from wallet import DB, save, bal, add_balance
try:
    from wallet import deduct_balance
except Exception:
    def deduct_balance(uid, amount):
        add_balance(uid, -int(amount))
PAYSTACK_SECRET = os.environ.get("PAYSTACK_SECRET", "")
HEADERS = {"Authorization": "Bearer " + PAYSTACK_SECRET}
def withdraw_fee(amount):
    return 20 if int(amount) < 500 else 50
def get_banks():
    try:
        r = requests.get("https://api.paystack.co/bank", params={"currency": "NGN"}, headers=HEADERS, timeout=20).json()
        banks = [{"name": b["name"], "code": b["code"]} for b in r.get("data", []) if b.get("active", True)]
        return sorted(banks, key=lambda x: x["name"])
    except Exception:
        return []
def resolve_account(bank_code, account_number):
    try:
        r = requests.get("https://api.paystack.co/bank/resolve", params={"account_number": account_number, "bank_code": bank_code}, headers=HEADERS, timeout=20).json()
        if r.get("status") and r.get("data"):
            return r["data"].get("account_name", "")
    except Exception:
        pass
    return ""
def create_withdrawal(uid, bank_code, bank_name, account_number, account_name, amount):
    amount = int(amount)
    if amount < 100:
        return {"error": "Minimum withdrawal is NGN 100"}
    fee = withdraw_fee(amount)
    total = amount + fee
    if bal(uid) < total:
        return {"error": "Insufficient balance. Need NGN {:,} ({} + {} fee). Your balance is NGN {:,}".format(total, amount, fee, bal(uid))}
    if not (str(account_number).isdigit() and len(str(account_number)) == 10):
        return {"error": "Enter correct 10-digit account number"}
    if not account_name:
        return {"error": "Account name not verified. Check bank and account number"}
    deduct_balance(uid, total)
    wid = "WD" + uuid.uuid4().hex[:10].upper()
    DB.setdefault("withdrawals", []).append({"id": wid, "uid": uid, "bank_code": str(bank_code), "bank_name": bank_name, "account_number": str(account_number), "account_name": account_name, "amount": amount, "fee": fee, "total": total, "status": "pending"})
    save()
    return {"id": wid, "amount": amount, "fee": fee, "total": total, "balance": bal(uid), "message": "Withdrawal requested: NGN {:,}\nFee: NGN {:,}\nTo: {} - {} {}\nStatus: Processing".format(amount, fee, account_name, bank_name, account_number)}
def find_withdrawal(wid):
    for w in DB.get("withdrawals", []):
        if w["id"] == wid:
            return w
    return None
def approve_withdrawal(wid):
    w = find_withdrawal(wid)
    if not w:
        return {"error": "Withdrawal not found"}
    if w["status"] != "pending":
        return {"error": "Already " + w["status"]}
    try:
        r = requests.post("https://api.paystack.co/transferrecipient", headers=HEADERS, json={"type": "nuban", "name": w["account_name"], "account_number": w["account_number"], "bank_code": w["bank_code"], "currency": "NGN"}, timeout=20).json()
        recipient = r.get("data", {}).get("recipient_code")
        if not recipient:
            return {"error": "Paystack recipient failed: " + str(r.get("message", "unknown"))}
        r2 = requests.post("https://api.paystack.co/transfer", headers=HEADERS, json={"source": "balance", "amount": int(w["amount"]) * 100, "recipient": recipient, "reason": "Bills World withdrawal " + wid, "reference": wid}, timeout=20).json()
        if not r2.get("status"):
            return {"error": "Paystack transfer failed: " + str(r2.get("message", "unknown"))}
    except Exception as e:
        return {"error": "Transfer error: " + type(e).__name__}
    w["status"] = "sent"
    save()
    return {"message": "Sent NGN {:,} to {} {} {}".format(w["amount"], w["account_name"], w["bank_name"], w["account_number"]), "withdrawal": w}
def reject_withdrawal(wid):
    w = find_withdrawal(wid)
    if not w:
        return {"error": "Withdrawal not found"}
    if w["status"] != "pending":
        return {"error": "Already " + w["status"]}
    w["status"] = "rejected"
    save()
    add_balance(w["uid"], int(w["total"]))
    return {"message": "Rejected and refunded NGN {:,} to customer wallet".format(w["total"]), "withdrawal": w}
