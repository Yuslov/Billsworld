import os
import re
import time
import uuid
import requests

VTU_USER_ID = os.environ.get("VTU_USER_ID", "").strip()
VTU_API_KEY = os.environ.get("VTU_API_KEY", "").strip()

BASE = "https://www.nellobytesystems.com"
CABLE_CHARGE = 50

PROVIDERS = [
    {"code": "".join(["d", "s", "t", "v"]), "name": "".join(["D", "S", "T", "V"])},
    {"code": "gotv", "name": "GOTV"},
    {"code": "startimes", "name": "StarTimes"},
    {"code": "".join(["show", "max"]), "name": "".join(["Show", "max"])},
]

_cache = {"time": 0, "packages": []}

def cable_charge():
    return CABLE_CHARGE

def cable_total(price):
    return int(price) + CABLE_CHARGE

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

def _provider_from_text(text):
    value = str(text or "").lower().replace(" ", "").replace("_", "").replace("-", "")
    for p in PROVIDERS:
        if p["code"] in value:
            return p["code"]
    return ""

def _walk(obj, provider=""):
    found = []

    if isinstance(obj, dict):
        keys = {str(k).lower().replace(" ", "_"): k for k in obj.keys()}

        current_provider = provider
        for key in ("cabletv", "cable_tv", "provider", "provider_code", "type", "cable"):
            if key in keys:
                found_provider = _provider_from_text(obj[keys[key]])
                if found_provider:
                    current_provider = found_provider

        code = ""
        for key in ("package_code", "product_code", "packagecode", "code", "package_id", "id"):
            if key in keys and obj[keys[key]]:
                code = str(obj[keys[key]]).strip()
                break

        name = ""
        for key in ("package_name", "product_name", "packagename", "name", "description", "package", "title"):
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

        if current_provider and code and name and price:
            if code.lower() not in [p["code"] for p in PROVIDERS]:
                found.append({
                    "provider": current_provider,
                    "code": code,
                    "name": name,
                    "price": price,
                })

        for key, value in obj.items():
            key_provider = _provider_from_text(key) or current_provider

            # Handle format like {"dstvpadi": "Package Name - 4400"}
            if isinstance(value, str) and key_provider:
                match = re.search(r"([0-9][0-9,]{2,})\s*$", value)
                if match and str(key).lower() not in [p["code"] for p in PROVIDERS]:
                    found.append({
                        "provider": key_provider,
                        "code": str(key).strip(),
                        "name": value.strip(),
                        "price": _money(match.group(1)),
                    })

            found.extend(_walk(value, key_provider))

    elif isinstance(obj, list):
        for item in obj:
            found.extend(_walk(item, provider))

    return found

def get_cable_providers():
    return PROVIDERS

def get_cable_packages(provider, force=False):
    provider = str(provider or "").lower().strip()
    now = int(time.time())

    if not force and _cache["packages"] and now - _cache["time"] < 600:
        packages = _cache["packages"]
    else:
        packages = []

        # Packages page says UserID only. Try that first, then with APIKey.
        for with_key in (False, True):
            try:
                result = _get("/APICableTVPackagesV2.asp", {}, with_key=with_key)
                packages = _walk(result)
            except Exception:
                packages = []
            if packages:
                break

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
        return False, "Choose provider again"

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
