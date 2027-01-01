import os, uuid, requests

# Bills World - Betting wallet funding (ClubKonnect / Nellobyte REST v1)
# Keys are read from Render environment only. Never paste key inside this file.
VTU_USER_ID = os.environ.get("VTU_USER_ID", "")
VTU_API_KEY = os.environ.get("VTU_API_KEY", "")
BASE = "https://api.nellobytesystems.com/v1"

def _headers():
    return {
        "Authorization": f"Bearer {VTU_API_KEY}",
        "X-User-ID": VTU_USER_ID,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }

def betting_charge(amount):
    """Rule: below 1000 = 50, 1000 and above = 100."""
    return 50 if int(amount) < 1000 else 100

def betting_total(amount):
    amount = int(amount)
    return amount + betting_charge(amount)

def get_betting_providers():
    try:
        r = requests.get(f"{BASE}/betting/providers", headers=_headers(), timeout=25)
        data = r.json()
    except Exception:
        return []
    rows = []
    if isinstance(data, dict):
        rows = data.get("BETTING_COMPANY") or data.get("betting_company") or []
    providers = []
    for x in rows:
        if not isinstance(x, dict):
            continue
        code = str(x.get("PRODUCT_CODE") or x.get("product_code") or "").strip()
        name = str(x.get("PRODUCT_NAME") or x.get("product_name") or code).strip()
        if not code:
            continue
        try:
            mn = int(float(x.get("MINAMOUNT") or 100))
        except Exception:
            mn = 100
        try:
            mx = int(float(x.get("MAXAMOUNT") or 50000))
        except Exception:
            mx = 50000
        providers.append({"code": code, "name": name, "min": mn, "max": mx})
    return providers

def verify_betting_customer(company_code, customer_id):
    try:
        r = requests.post(
            f"{BASE}/verify/betting",
            headers=_headers(),
            json={"BettingCompany": str(company_code), "CustomerID": str(customer_id).strip()},
            timeout=30,
        )
        data = r.json()
    except Exception:
        return False, "Verification failed. Try again."
    status = str(data.get("status", "")).upper()
    if status == "VERIFIED" or data.get("valid") is True:
        name = str(data.get("customer_name") or data.get("customername") or "").strip()
        return True, name
    return False, str(data.get("message") or "Customer ID not verified. Check company and ID.")

def fund_betting_account(company_code, customer_id, amount, phone=""):
    """Returns (state, result). state: completed | pending | failed.
    Pending: do not refund yet, do not retry with a new RequestID."""
    amount = int(amount)
    request_id = "BW-BET-" + uuid.uuid4().hex[:20]
    body = {
        "BettingCompany": str(company_code),
        "CustomerID": str(customer_id).strip(),
        "Amount": str(amount),
        "RequestID": request_id,
    }
    if phone:
        body["PhoneNo"] = str(phone).strip()
    try:
        r = requests.post(f"{BASE}/orders/betting", headers=_headers(), json=body, timeout=35)
        data = r.json()
    except Exception:
        return "pending", {"requestid": request_id, "message": "No response. Check order before refund."}
    if not isinstance(data, dict):
        return "pending", {"requestid": request_id}
    data.setdefault("requestid", request_id)
    status = str(data.get("status", "")).upper()
    if status == "ORDER_COMPLETED":
        return "completed", data
    if status in ("ORDER_RECEIVED", "ORDER_PENDING", "ORDER_PROCESSING", "ORDER_PROCESSED"):
        return "pending", data
    return "failed", data
