import os
import re
import uuid
import requests

VTU_USER_ID = os.environ.get("VTU_USER_ID", "").strip()
VTU_API_KEY = os.environ.get("VTU_API_KEY", "").strip()

BASE = "https://www.nellobytesystems.com"
CABLE_CHARGE = 50

PROVIDERS = [
    {"code": "【entity-dstv¦canonical_name=DSTV】", "name": "【entity-DSTV¦canonical_name=DSTV】"},
    {"code": "gotv", "name": "GOTV"},
    {"code": "startimes", "name": "StarTimes"},
    {"code": "【entity-showmax¦canonical_name=Showmax】", "name": "【entity-Showmax¦canonical_name=Showmax】"},
]

_cache = {"time": 0, "packages": []}

def cable_charge():
    return CABLE_CHARGE

def cable_total(price):
    return int(price) + CABLE_CHARGE

def _get(path, params):
    data = {"UserID": VTU_USER_ID, "APIKey": VTU_API_KEY}
    data.update(params)
    r = requests.get(BASE + path, params=data, timeout=30)
    return r.json()

def _money(value):
    try:
        return int(float(str(value).replace(",", "").replace("₦", "").strip()))
    except Exception:
        return 0

def _walk(obj, provider=""):
    found = []

    if isinstance(obj, dict):
        keys = {str(k).lower(): k for k in obj.keys()}

        current_provider = provider
        for key in ("cabletv", "cable_tv", "provider", "provider_code", "type"):
            if key in keys:
                value = str(obj[keys[key]]).lower()
                for p in PROVIDERS:
                    if p["code"] in value:
                        current_provider = p["code"]

        code = ""
        for key in ("package_code", "product_code", "code", "package", "id"):
            if key in keys and obj[keys[key]]:
                code = str(obj[keys[key]]).strip()
                break

        name = ""
        for key in ("package_name", "product_name", "name", "description", "package"):
            if key in keys and obj[keys[key]]:
                name = str(obj[keys[key]]).strip()
                break

        price = 0
        for key in ("price", "amount", "package_price", "selling_price", "cost"):
            if key in keys:
                price = _money(obj[keys[key]])
                if price:
                    break

        if current_provider and code and name and price:
            # Avoid treating provider rows as packages
            if code.lower() not in ("【entity-dstv¦canonical_name=DSTV】", "gotv", "startimes", "【entity-showmax¦canonical_name=Showmax】"):
                found.append({
                    "provider": current_provider,
                    "code": code,
                    "name": name,
                    "price": price,
                })

        for key, value in obj.items():
            key_provider = current_provider
            lowered = str(key).lower()
            for p in PROVIDERS:
                if p["code"] in lowered:
                    key_provider = p["code"]
            found.extend(_walk(value, key_provider))

    elif isinstance(obj, list):
        for item in obj:
            found.extend(_walk(item, provider))

    return found

def get_cable_providers():
    return PROVIDERS

def get_cable_packages(provider, force=False):
    import time

    provider = str(provider or "").lower().strip()
    now = int(time.time())

    if not force and _cache["packages"] and now - _cache["time"] < 600:
        packages = _cache["packages"]
    else:
        try:
            result = _get("/APICableTVPackagesV2.asp", {})
            packages = _walk(result)
        except Exception:
            packages = []

        # Remove duplicates
        clean = []
        seen = set()
        for p in packages:
            key = (p["provider"], p["code"])
            if key not in seen:
                seen.add(key)
                clean.append(p)

        packages = clean
        if packages:
            _cache["time"] = now
            _cache["packages"] = packages

    return [p for p in packages if p["provider"] == provider]

def find_cable_package(provider, package_code):
    for p in get_cable_packages(provider, force=True):
        if str(p["code"]) == str(package_code):
            return p
    return None

def verify_cable_customer(provider, smartcard):
    provider = str(provider or "").lower().strip()
    smartcard = re.sub(r"\D", "", str(smartcard or ""))

    if provider not in [p["code"] for p in PROVIDERS]:
        return False, "Choose DSTV, GOTV, StarTimes or Showmax"

    if len(smartcard) < 8:
        return False, "Enter correct Smartcard / IUC number"

    try:
        result = _get("/APIVerifyCableTVV1.asp", {
            "CableTV": provider,
            "SmartCardNo": smartcard,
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
        return False, "Invalid Smartcard / IUC number"

    return True, name

def buy_cable(provider, package_code, smartcard, phone):
    provider = str(provider or "").lower().strip()
    smartcard = re.sub(r"\D", "", str(smartcard or ""))
    phone = re.sub(r"\D", "", str(phone or ""))
    request_id = "BW" + uuid.uuid4().hex[:18]

    try:
        result = _get("/APICableTVV1.asp", {
            "CableTV": provider,
            "Package": package_code,
            "SmartCardNo": smartcard,
            "PhoneNo": phone,
            "RequestID": request_id,
        })
    except Exception:
        return "pending", "Processing. Do not pay again yet."

    status = str(
        result.get("status")
        or result.get("orderstatus")
        or result.get("order_status")
        or ""
    ).upper()

    if status in ("ORDER_COMPLETED", "COMPLETED", "SUCCESS", "SUCCESSFUL"):
        return "success", status

    if status in (
        "ORDER_RECEIVED",
        "ORDER_PROCESSING",
        "ORDER_PENDING",
        "ORDER_ONHOLD",
        "PROCESSING",
        "PENDING",
    ):
        return "pending", status

    return "failed", status or "FAILED"
