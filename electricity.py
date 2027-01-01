import os
import re
import time
import uuid
import requests

VTU_USER_ID = os.environ.get("VTU_USER_ID", "").strip()
VTU_API_KEY = os.environ.get("VTU_API_KEY", "").strip()

BASE = "https://www.nellobytesystems.com"
ELECTRICITY_CHARGE = 50
MIN_AMOUNT = 500

COMPANIES = [
    {"code": "01", "name": "Eko Electric - EKEDC"},
    {"code": "02", "name": "Ikeja Electric - IKEDC"},
    {"code": "03", "name": "Abuja Electric - AEDC"},
    {"code": "04", "name": "Kano Electric - KEDC"},
    {"code": "05", "name": "Port Harcourt Electric - PHEDC"},
    {"code": "07", "name": "Ibadan Electric - IBEDC"},
    {"code": "08", "name": "Kaduna Electric - KAEDC"},
    {"code": "09", "name": "Enugu Electric - EEDC"},
    {"code": "10", "name": "Benin Electric - BEDC"},
    {"code": "11", "name": "Yola Electric - YEDC"},
    {"code": "12", "name": "Aba Electric - APLE"},
]

METER_TYPES = [
    {"code": "01", "name": "Prepaid"},
    {"code": "02", "name": "Postpaid"},
]

def electricity_charge():
    return ELECTRICITY_CHARGE

def electricity_total(amount):
    return int(amount) + ELECTRICITY_CHARGE

def get_electricity_companies():
    return COMPANIES

def get_meter_types():
    return METER_TYPES

def _get(path, params):
    data = {"UserID": VTU_USER_ID, "APIKey": VTU_API_KEY}
    data.update(params)
    r = requests.get(BASE + path, params=data, timeout=30)
    return r.json()

def verify_meter(company, meter_type, meter_no):
    company = str(company or "").strip()
    meter_type = str(meter_type or "").strip()
    meter_no = re.sub(r"\D", "", str(meter_no or ""))

    if company not in [c["code"] for c in COMPANIES]:
        return False, "Choose electricity company"

    if meter_type not in ("01", "02"):
        return False, "Choose Prepaid or Postpaid"

    if len(meter_no) < 8:
        return False, "Enter correct meter number"

    try:
        result = _get("/APIVerifyElectricityV1.asp", {
            "ElectricCompany": company,
            "MeterNo": meter_no,
            "MeterType": meter_type,
        })
    except Exception:
        return False, "Verification failed. Try again."

    name = str(
        result.get("customer_name")
        or result.get("customerName")
        or result.get("name")
        or ""
    ).strip()

    if not name or "INVALID" in name.upper():
        return False, "Invalid meter number"

    return True, name

def _token_from(result):
    for key in ("metertoken", "meter_token", "token", "pin", "credit_token"):
        value = str(result.get(key) or "").strip()
        if value and value not in ("0", "000000"):
            return value
    return ""

def _status_from(result):
    return str(
        result.get("status")
        or result.get("orderstatus")
        or result.get("order_status")
        or ""
    ).upper()

def buy_electricity(company, meter_type, meter_no, amount, phone):
    company = str(company or "").strip()
    meter_type = str(meter_type or "").strip()
    meter_no = re.sub(r"\D", "", str(meter_no or ""))
    phone = re.sub(r"\D", "", str(phone or ""))
    amount = int(amount)
    request_id = "BW" + uuid.uuid4().hex[:18]

    try:
        result = _get("/APIElectricityV1.asp", {
            "ElectricCompany": company,
            "MeterType": meter_type,
            "MeterNo": meter_no,
            "Amount": amount,
            "PhoneNo": phone,
            "RequestID": request_id,
        })
    except Exception:
        return "pending", "", "Processing. Do not pay again yet."

    status = _status_from(result)
    token = _token_from(result)

    # If still processing, check same order few times to get token.
    # Do not submit another purchase.
    for _ in range(4):
        if token or status in ("ORDER_COMPLETED", "COMPLETED", "SUCCESS", "SUCCESSFUL"):
            break
        if status not in ("ORDER_RECEIVED", "ORDER_PROCESSING", "ORDER_PENDING", "ORDER_ONHOLD", "PROCESSING", "PENDING"):
            break
        time.sleep(5)
        try:
            result = _get("/APIQueryV1.asp", {"RequestID": request_id})
            status = _status_from(result) or status
            token = _token_from(result) or token
        except Exception:
            pass

    if status in ("ORDER_COMPLETED", "COMPLETED", "SUCCESS", "SUCCESSFUL"):
        return "success", token, status

    if status in (
        "ORDER_RECEIVED",
        "ORDER_PROCESSING",
        "ORDER_PENDING",
        "ORDER_ONHOLD",
        "PROCESSING",
        "PENDING",
    ):
        return "pending", token, status

    return "failed", "", status or "FAILED"
