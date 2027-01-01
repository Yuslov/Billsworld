import os,uuid,requests

CK="https://www.nellobytesystems.com"
USER_ID=(os.environ.get("VTU_USER_ID") or os.environ.get("CLUBKONNECT_USER_ID") or os.environ.get("NELLOBYTE_USER_ID") or os.environ.get("CK_USER_ID") or "")
API_KEY=(os.environ.get("VTU_API_KEY") or os.environ.get("CLUBKONNECT_API_KEY") or os.environ.get("NELLOBYTE_API_KEY") or os.environ.get("CK_API_KEY") or "")
CHARGE=200

FALLBACK=[
 {"code":"waecdirect","name":"WAEC Result Checker PIN","price":5000},
]

def exam_charge(price=0):
 return CHARGE

def exam_total(price):
 return int(price)+CHARGE

def _price(v):
 try:
  return int(float(str(v).replace(",","").replace("₦","").strip()))
 except Exception:
  return 0

def _find(obj,parent=""):
 out=[]
 if isinstance(obj,dict):
  low={str(k).lower():k for k in obj}
  def get(names):
   for n in names:
    if n in low:
     return obj[low[n]]
  price=_price(get(["price","amount","cost","selling_price","sellingprice","amountcharged"]))
  code=get(["examtype","exam_type","product_code","productcode","package_code","code","id","type"])
  name=get(["product_name","productname","package_name","name","description","title","ordertype"])
  if price>0 and (code or parent):
   code=str(code or parent).strip()
   if code.lower() not in ("price","amount","cost"):
    out.append({"code":code,"name":str(name or code).strip(),"price":price})
  for k,v in obj.items():
   out+=_find(v,str(k))
 elif isinstance(obj,list):
  for i in obj:
   out+=_find(i,parent)
 return out

def get_exam_packages(force=False):
 if USER_ID:
  tries=[
   ("APIWAECPackagesV2.asp",{"UserID":USER_ID}),
   ("APIWAECPackagesV2",{"UserID":USER_ID}),
   ("APIWAECPackagesV2.asp",{"UserID":USER_ID,"APIKey":API_KEY}),
   ("APIWAECPackages.asp",{"UserID":USER_ID}),
  ]
  for endpoint,params in tries:
   try:
    r=requests.get(CK+"/"+endpoint,params=params,timeout=20)
    print("exams packages",endpoint,r.status_code,r.text[:200],flush=True)
    if r.status_code!=200:
     continue
    packages=_find(r.json())
    unique={}
    for p in packages:
     unique[p["code"].lower()]=p
    if unique:
     return sorted(unique.values(),key=lambda x:x["price"])
   except Exception as e:
    print("exams packages error",endpoint,type(e).__name__,flush=True)
 print("exams using fallback WAEC package",flush=True)
 return FALLBACK

def find_exam_package(code):
 code=str(code or "").strip().lower()
 for p in get_exam_packages():
  if p["code"].lower()==code:
   return p
 return None

def buy_exam_pin(package_code,phone):
 if not USER_ID or not API_KEY:
  return "failed","","Missing VTU credentials"
 params={
  "UserID":USER_ID,
  "APIKey":API_KEY,
  "ExamType":str(package_code),
  "PhoneNo":str(phone),
  "RequestID":"BW"+uuid.uuid4().hex[:18],
  "CallBackURL":"https://example.com/callback",
 }
 try:
  r=requests.get(CK+"/APIWAECV1.asp",params=params,timeout=40)
  print("exams buy",r.status_code,r.text[:500],flush=True)
  result=r.json()
 except Exception as e:
  print("exams buy error",type(e).__name__,flush=True)
  return "pending","","Network error after sending request"
 status=str(result.get("status") or result.get("orderstatus") or "").upper()
 details=str(result.get("carddetails") or result.get("card_details") or result.get("details") or result.get("pin") or "").strip()
 if "ORDER_COMPLETED" in status:
  return "completed",details,result
 if any(x in status for x in ("RECEIVED","PENDING","PROCESSING","ONHOLD")):
  return "pending",details,result
 return "failed",details,result