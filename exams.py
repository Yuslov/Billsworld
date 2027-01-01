import os
import re
import time
import uuid
import requests

VTU_USER_ID = os.environ.get("VTU_USER_ID", "").strip()
VTU_API_KEY = os.environ.get("VTU_API_KEY", "").strip()

BASE = "https://www.nellobytesystems.com"
EXAM_CHARGE = 200

_cache = {"time": 0, "packages": []}

def exam_charge():
    return EXAM_CHARGE

def exam_total(price):
    return int(price) + EXAM_CHARGE

def _get(path, params, with_key=True):
    data = {"UserID": VTU_USER_ID}
    if with_key:
        data["APIKey"] = VTU_API_KEY
    data.update(params)
    r = requests.get(BASE + path, params=data, timeout=30)
    return r.json()

def _money(value):
    try:
        return int(float(str(value).replace(",", "").replace("₦", "").replace("NGN", "").strip()))
    except Exception:
        return 0

def _walk(obj):
    found = []

    if isinstance(obj, dict):
        keys = {str(k).lower().replace(" ", "_"): k for k in obj.keys()}

        code = ""
        for key in ("examtype", "exam_type", "package_code", "product_code", "packagecode", "code", "package_id", "id"):
            if key in keys and obj[keys[key]]:
                code = str(obj[keys[key]]).strip()
                break

        name = ""
        for key in ("package_name", "product_name", "packagename", "name", "description", "package", "title", "exam_name"):
            if key in keys and obj[keys[key]]:
                name = str(obj[keys[key]]).strip()
                break

        if not code and "package" in keys:
            code = str(obj[keys["package"]]).strip()

        price = 0
        for key in ("price", "amount", "package_price", "package_amount", "selling_price", "cost", "value", "rate"):
            if key in keys:
                price = _money(obj[keys[key]])
                if price:
                    break

        if not price and name:
            match = re.search(r"([0-9][0-9,]{2,})\s*$", name)
            if match:
                price = _money(match.group(1))

        if code and name and price:
            found.append({"code": code, "name": name, "price": price})

        for key, value in obj.items():
            if isinstance(value, str):
                match = re.search(r"([0-9][0-9,]{2,})\s*$", value)
                if match and len(str(key)) > 2:
                    found.append({
                        "code": str(key).strip(),
                        "name": value.strip(),
                        "price": _money(match.group(1)),
                    })
            found.extend(_walk(value))

    elif isinstance(obj, list):
        for item in obj:
            found.extend(_walk(item))

    return found

def get_exam_packages(force=False):
    now = int(time.time())

    if not force and _cache["packages"] and now - _cache["time"] < 600:
        return _cache["packages"]

    packages = []
    for with_key in (False, True):
        try:
            result = _get("/APIWAECPackagesV2.asp", {}, with_key=with_key)
            packages = _walk(result)
        except Exception:
            packages = []
        if packages:
            break

    clean = []
    seen = set()
    for p in packages:
        if p["code"] not in seen:
            seen.add(p["code"])
            clean.append(p)

    if clean:
        _cache["time"] = now
        _cache["packages"] = clean

    return clean

def find_exam_package(package_code):
    for p in get_exam_packages(force=True):
        if str(p["code"]) == str(package_code):
            return p
    return None

def _details_from(result):
    for key in ("carddetails", "card_details", "details", "pin", "serialno", "serial_no"):
        value = str(result.get(key) or "").strip()
        if value:
            return value
    return ""

def _status_from(result):
    return str(
        result.get("status")
        or result.get("orderstatus")
        or result.get("order_status")
        or ""
    ).upper()

def buy_exam_pin(package_code, phone):
    phone = re.sub(r"\D", "", str(phone or ""))
    request_id = "BW" + uuid.uuid4().hex[:18]

    try:
        result = _get("/APIWAECV1.asp", {
            "ExamType": package_code,
            "PhoneNo": phone,
            "RequestID": request_id,
        })
    except Exception:
        return "pending", "", "Processing. Do not pay again yet."

    status = _status_from(result)
    details = _details_from(result)

    for _ in range(4):
        if details or status in ("ORDER_COMPLETED", "COMPLETED", "SUCCESS", "SUCCESSFUL"):
            break
        if status not in ("ORDER_RECEIVED", "ORDER_PROCESSING", "ORDER_PENDING", "ORDER_ONHOLD", "PROCESSING", "PENDING"):
            break
        time.sleep(5)
        try:
            result = _get("/APIQueryV1.asp", {"RequestID": request_id})
            status = _status_from(result) or status
            details = _details_from(result) or details
        except Exception:
            pass

    if status in ("ORDER_COMPLETED", "COMPLETED", "SUCCESS", "SUCCESSFUL"):
        return "success", details, status

    if status in (
        "ORDER_RECEIVED",
        "ORDER_PROCESSING",
        "ORDER_PENDING",
        "ORDER_ONHOLD",
        "PROCESSING",
        "PENDING",
    ):
        return "pending", details, status

    return "failed", "", status or "FAILED"
